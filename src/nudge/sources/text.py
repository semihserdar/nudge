"""Reads a note written by any editor as text."""

from __future__ import annotations

import codecs
from pathlib import Path

MAX_NOTE_BYTES = 2_000_000
"""A larger file is a log or an export rather than a note, and is not read."""
_REPLACEMENT = "\ufffd"
_UTF16_MARKS = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)


def inside(path: Path, folder: Path) -> bool:
    """Whether ``path`` is in the resolved ``folder`` once links are followed. A link in a folder
    the user chose does not open the place it points to."""
    return not path.is_symlink() or path.resolve().is_relative_to(folder)


def read_text(path: Path) -> str:
    return decode(path.read_bytes())


def decode(data: bytes) -> str:
    """UTF-8, UTF-16 with a byte order mark, or Windows-1254, the encoding older Turkish Windows
    editors save as "ANSI". Line ends become ``\\n``."""
    if data.startswith(_UTF16_MARKS):
        text = data.decode("utf-16", errors="replace")
    else:
        text = data.decode("utf-8-sig", errors="replace")
        broken = text.count(_REPLACEMENT)
        # A UTF-8 file with a damaged byte still decodes most of its letters; a Windows-1254 file
        # decodes none of its Turkish ones.
        if broken and broken > sum(char > "\x7f" for char in text) - broken:
            text = data.decode("cp1254", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")
