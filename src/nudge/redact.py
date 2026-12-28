"""Masking of secrets before text leaves the machine.

Every source passes its text through :func:`redact`, so a token pasted into a note or a commit
subject is never sent to an LLM provider. The patterns are deliberately broad: a false
positive costs a masked word, a false negative leaks a credential. They still only know
common ways to write a secret, so documents that hold credentials belong outside the folders nudge
may read.
"""

from __future__ import annotations

import re

MASK = "[REDACTED]"

_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Provider API keys: sk-..., sk-ant-..., sk-or-v1-...
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),
    # Stripe, Google and Slack
    re.compile(r"\b[srp]k_(?:live|test)_[A-Za-z0-9]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    re.compile(r"\bxox[abeoprs]-[A-Za-z0-9\-]{10,}"),
    # An authorization header: Bearer <token>. A digit tells a token from ordinary words.
    re.compile(r"(?i)(?<=\bbearer )(?=\S*\d)[A-Za-z0-9._~+/=\-]{16,}"),
    # GitHub and GitLab tokens
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_\-]{20,}"),
    # AWS access key id
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # JSON Web Tokens
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    # Private key blocks
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    # Credentials inside URLs: scheme://user:password@host
    re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"),
)

# Words that announce a password, in English and Turkish. "ş" and "İ" may be stored decomposed, and
# people also type them without the marks. A prefix needs no rule (DB_PASSWORD, dbPassword).
_PASSWORD = (
    r"(?:password|passwd|passphrase|parola|(?:ş|s\u0327?)i\u0307?fre)"
    r"(?:s[iı]|[mn](?:[iı]z)?|ler[iı]?|lar[iı]?)?"
    r"|(?<![^\W_])(?:pass|pwd|pw)(?![^\W_])"
)
_OTHER_SECRET = (
    r"secret|token|(?:api|access)[ _-]?key|(?:api|erişim|gizli)[ _-]anahtar[ıi]?|client[ _-]?secret"
)
_NAME = rf"(?:{_PASSWORD}|{_OTHER_SECRET})"
_QUOTES = r"[*_`\"']{0,3}"

# name: value, name = value, name -> value; the name may be bold, quoted or carry a note in
# parentheses, and the value may be quoted or start a list on the next line. Only the value goes.
_ASSIGNMENT = re.compile(
    rf"(?i)(?P<before>{_NAME}{_QUOTES}(?:[ \t]*\([^)\n]{{0,40}}\))?\s*"
    rf"(?:->|=>|→|[:=]+|[-\u2013](?=\s)){_QUOTES}\s*(?:[-*+]\s+)?)"
    r"(?:(?P<quote>[\"'`])(?P<quoted>[^\n]+?)(?P=quote)|\S{3,})"
)
# "parola abc123", "password is abc123": without a separator, only a value that holds a digit is
# taken for a password.
_BARE = re.compile(rf"(?i)(?P<before>(?:{_PASSWORD})[ \t]+(?:is[ \t]+)?)(?=\S*\d)\S{{6,}}")

_SECRET_CELL = re.compile(rf"(?i){_NAME}")
_TABLE_RULE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|[\s:|-]*$")


def redact(text: str) -> str:
    """Return ``text`` with secrets replaced by :data:`MASK`."""
    for pattern in _PATTERNS:
        text = pattern.sub(MASK, text)
    if "|" in text:
        text = _redact_tables(text)
    text = _ASSIGNMENT.sub(_mask_value, text)
    return _BARE.sub(lambda m: m["before"] + MASK, text)


def holds_known_secret(text: str) -> bool:
    """Whether a key, token or credential of a known format is in ``text``. It leaves out the broad
    name-and-value rules of :func:`redact`, which also match ordinary code."""
    return any(pattern.search(text) for pattern in _PATTERNS)


def _mask_value(match: re.Match[str]) -> str:
    quote = match["quote"] or ""
    return f"{match['before']}{quote}{MASK}{quote}"


def _redact_tables(text: str) -> str:
    """Mask the cells under a secret's column heading, and the cell to the right of its name."""
    lines = text.split("\n")
    columns: set[int] = set()
    for number, line in enumerate(lines):
        if "|" not in line:
            columns = set()
            continue
        if _TABLE_RULE.match(line):
            continue
        cells = line.split("|")
        named = {index for index, cell in enumerate(cells) if _SECRET_CELL.search(cell)}
        if number + 1 < len(lines) and _TABLE_RULE.match(lines[number + 1]):
            columns = named
            continue
        for index in columns | {index + 1 for index in named}:
            if index < len(cells) and cells[index].strip():
                cells[index] = f" {MASK} "
        lines[number] = "|".join(cells)
    return "\n".join(lines)
