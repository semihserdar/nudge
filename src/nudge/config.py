"""Settings loaded from a TOML file.

Every key is validated on load: an unknown key is an error, so a typo is reported instead of
silently falling back to a default.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

CONFIG_ENV_VAR = "NUDGE_CONFIG"
DEFAULT_CONFIG_PATH = Path("config/nudge.toml")
DEFAULT_DATA_DIR = "~/.local/share/nudge"
DEFAULT_FIRST_RUN_DAYS = 1
LLM_PROVIDERS = ("none", "openai_compatible")


class ConfigError(ValueError):
    """The configuration file is missing or invalid."""


@dataclass(frozen=True)
class ObsidianSettings:
    vault: Path
    include_folders: tuple[str, ...] = ()
    """Folders or single notes, as paths inside the vault. Empty means the whole vault."""
    exclude_folders: tuple[str, ...] = (".obsidian", ".trash")
    max_note_chars: int = 8000


@dataclass(frozen=True)
class GitSettings:
    roots: tuple[Path, ...] = ()
    max_depth: int = 3
    command_timeout_s: float = 10.0
    agent_search: bool = True
    """Whether an agent may search commit subjects; what it finds is sent to the model."""


@dataclass(frozen=True)
class ProjectContextSettings:
    """A folder of project documents, under any name: ``decisions/``, ``work/`` and a
    follow-up list of deferred findings."""

    path: Path
    followups_file: str = "followups.md"


@dataclass(frozen=True)
class LLMSettings:
    provider: str = "none"
    model: str = ""
    base_url: str = ""
    api_key_env: str = "NUDGE_LLM_API_KEY"
    max_steps: int = 25
    max_total_tokens: int = 200_000

    @property
    def configured(self) -> bool:
        return self.provider != "none"


@dataclass(frozen=True)
class Settings:
    config_path: Path
    data_dir: Path
    first_run_days: int = DEFAULT_FIRST_RUN_DAYS
    obsidian: ObsidianSettings | None = None
    git: GitSettings = field(default_factory=GitSettings)
    project_context: ProjectContextSettings | None = None
    llm: LLMSettings = field(default_factory=LLMSettings)
    agent_llm_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)

    @property
    def database_path(self) -> Path:
        return self.data_dir / "nudge.sqlite3"

    def llm_for(self, agent_name: str) -> LLMSettings:
        """LLM settings of one agent: the [llm] table with its [llm.agents.<name>] overrides."""
        override = self.agent_llm_overrides.get(agent_name)
        if not override:
            return self.llm
        return replace(self.llm, **override)

    def api_key_for(self, llm: LLMSettings) -> str | None:
        """The API key, from the environment first and then from a .env file beside the project."""
        value = os.environ.get(llm.api_key_env)
        if value:
            return value
        env_file = self.config_path.parent.parent / ".env"
        return read_dotenv(env_file).get(llm.api_key_env) or None


def load_settings(path: Path | None = None) -> Settings:
    """Load settings from ``path``, $NUDGE_CONFIG or config/nudge.toml, in that order."""
    config_path = path or Path(os.environ.get(CONFIG_ENV_VAR, DEFAULT_CONFIG_PATH))
    if not config_path.is_file():
        raise ConfigError(
            f"Configuration file not found: {config_path}. "
            "Copy config/nudge.example.toml to config/nudge.toml and adjust it."
        )
    try:
        raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{config_path}: {exc}") from exc
    return parse_settings(raw, config_path=config_path.resolve())


_IGNORED_SECTIONS = {"claude"}
"""Sections nudge has no use for but accepts, so a configuration file that has one still loads."""


def parse_settings(raw: dict[str, Any], *, config_path: Path) -> Settings:
    _reject_unknown(
        raw,
        {"data_dir", "first_run_days", "obsidian", "git", "project_context", "llm"}
        | _IGNORED_SECTIONS,
        "top level",
    )
    base_dir = config_path.parent.parent

    data_dir = _resolve_path(raw.get("data_dir", DEFAULT_DATA_DIR), base_dir)
    first_run_days = raw.get("first_run_days", DEFAULT_FIRST_RUN_DAYS)
    if type(first_run_days) is not int or first_run_days < 1:
        raise ConfigError("first_run_days must be a whole number of days, at least 1")
    obsidian = _parse_obsidian(raw["obsidian"]) if "obsidian" in raw else None
    git = _parse_section(GitSettings, raw.get("git", {}), "git")
    project_context = (
        _parse_project_context(raw["project_context"]) if "project_context" in raw else None
    )

    llm_raw = dict(raw.get("llm", {}))
    agent_tables = llm_raw.pop("agents", {})
    llm = _parse_section(LLMSettings, llm_raw, "llm")
    _validate_llm(llm, "llm")

    overrides: dict[str, dict[str, Any]] = {}
    for agent_name, table in agent_tables.items():
        section = f"llm.agents.{agent_name}"
        merged = _parse_section(LLMSettings, {**llm_raw, **table}, section)
        _validate_llm(merged, section)
        overrides[agent_name] = {name: getattr(merged, name) for name in table}

    _ensure_outside_sources(data_dir, obsidian, git, project_context)
    return Settings(
        config_path=config_path,
        data_dir=data_dir,
        first_run_days=first_run_days,
        obsidian=obsidian,
        git=git,
        project_context=project_context,
        llm=llm,
        agent_llm_overrides=overrides,
    )


def read_dotenv(path: Path) -> dict[str, str]:
    """Minimal KEY=VALUE reader: comments and blank lines are skipped, quotes are stripped."""
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, _, value = stripped.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
    return values


def is_inner_path(entry: str) -> bool:
    """Whether ``entry`` names something inside a folder. "" and "." have no parts and would
    silently stand for the whole folder."""
    path = Path(entry)
    return bool(path.parts) and not path.is_absolute() and ".." not in path.parts


def _parse_obsidian(table: dict[str, Any]) -> ObsidianSettings:
    if "vault" not in table:
        raise ConfigError("obsidian: 'vault' is required")
    settings = _parse_section(ObsidianSettings, table, "obsidian")
    for entry in settings.include_folders:
        if not is_inner_path(entry):
            raise ConfigError(f"obsidian.include_folders: '{entry}' is not a path inside the vault")
    return settings


def _parse_project_context(table: dict[str, Any]) -> ProjectContextSettings:
    if "path" not in table:
        raise ConfigError("project_context: 'path' is required")
    settings = _parse_section(ProjectContextSettings, table, "project_context")
    if settings.followups_file and not is_inner_path(settings.followups_file):
        raise ConfigError("project_context.followups_file: must be a path inside project_context")
    return settings


def _parse_section[T](cls: type[T], table: dict[str, Any], section: str) -> T:
    _reject_unknown(table, _field_names(cls), section)
    defaults = {f.name: f for f in fields(cls)}  # type: ignore[arg-type]
    values: dict[str, Any] = {}
    for name, value in table.items():
        values[name] = _coerce(value, defaults[name].type, f"{section}.{name}")
    return cls(**values)


def _coerce(value: Any, annotation: Any, key: str) -> Any:
    annotation = str(annotation)
    if annotation == "Path":
        return _resolve_path(_expect(value, str, key), None)
    if annotation == "tuple[Path, ...]":
        return tuple(
            _resolve_path(_expect(item, str, key), None) for item in _expect(value, list, key)
        )
    if annotation == "tuple[str, ...]":
        return tuple(_expect(item, str, key) for item in _expect(value, list, key))
    if annotation == "int":
        if isinstance(value, bool):
            raise ConfigError(f"{key}: expected an integer")
        return _expect(value, int, key)
    if annotation == "bool":
        return _expect(value, bool, key)
    if annotation == "float":
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ConfigError(f"{key}: expected a number")
        return float(value)
    if annotation == "str":
        return _expect(value, str, key)
    raise ConfigError(f"{key}: unsupported setting type {annotation}")


def _expect[V](value: Any, kind: type[V], key: str) -> V:
    if not isinstance(value, kind):
        raise ConfigError(f"{key}: expected {kind.__name__}, got {type(value).__name__}")
    return value


def _resolve_path(value: str, base_dir: Path | None) -> Path:
    path = Path(value).expanduser()
    if base_dir is not None and not path.is_absolute():
        path = base_dir / path
    return path


def _ensure_outside_sources(
    data_dir: Path,
    obsidian: ObsidianSettings | None,
    git: GitSettings,
    project_context: ProjectContextSettings | None,
) -> None:
    """nudge writes only to data_dir, so data_dir must not lie inside a source it reads."""
    sources: list[tuple[str, Path]] = [("git.roots", root) for root in git.roots]
    if project_context is not None:
        sources.append(("project_context.path", project_context.path))
    if obsidian is not None:
        sources.append(("obsidian.vault", obsidian.vault))
    for key, source in sources:
        if holds(source, data_dir):
            raise ConfigError(
                f"data_dir {data_dir} is inside {key} {source}; nudge never writes to the "
                f"sources it reads. Use a directory outside them, such as {DEFAULT_DATA_DIR}."
            )


def holds(folder: Path, path: Path) -> bool:
    """Whether ``path`` is ``folder`` or lies inside it."""
    return path.expanduser().resolve().is_relative_to(folder.expanduser().resolve())


def _validate_llm(llm: LLMSettings, section: str) -> None:
    if llm.provider not in LLM_PROVIDERS:
        raise ConfigError(f"{section}.provider: must be one of {', '.join(LLM_PROVIDERS)}")
    if llm.provider != "none" and not llm.model:
        raise ConfigError(f"{section}.model: required when provider is '{llm.provider}'")
    if llm.max_steps < 1:
        raise ConfigError(f"{section}.max_steps: must be at least 1")


def _field_names(cls: type) -> set[str]:
    return {f.name for f in fields(cls)}


def _reject_unknown(table: dict[str, Any], allowed: set[str], section: str) -> None:
    if not isinstance(table, dict):
        raise ConfigError(f"{section}: expected a table")
    unknown = sorted(set(table) - allowed)
    if unknown:
        raise ConfigError(f"{section}: unknown key(s): {', '.join(unknown)}")
