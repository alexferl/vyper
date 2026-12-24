import json
import logging
import os
import pathlib
import tomllib
from collections.abc import Mapping
from typing import Any

import yaml

from . import errors

log = logging.getLogger("vyper.util")


class ConfigParserError(Exception):
    """Denotes failing to parse configuration file."""

    def __init__(self, message: str, *args: object) -> None:
        self.message = message
        super().__init__(message, *args)

    def __str__(self) -> str:
        return f"While parsing config: {self.message}"


def abs_pathify(in_path: str | os.PathLike[str]) -> pathlib.Path | None:
    log.info("Trying to resolve absolute path to %s", in_path)

    try:
        return pathlib.Path(in_path).resolve()
    except (OSError, RuntimeError) as exc:
        log.error("Couldn't discover absolute path: %s", exc)
        return None


def exists(path: str | os.PathLike[str]) -> bool:
    try:
        os.stat(path)
    except OSError:
        return False
    return True


def unmarshall_config_reader(
    reader: str | bytes | Mapping[str, Any],
    data: dict[str, Any],
    config_type: str,
) -> dict[str, Any]:
    """Parse a configuration document and merge it into ``data``."""
    config_type = config_type.lower()

    if isinstance(reader, Mapping):
        data.update(reader)
        return data

    if config_type in ("yaml", "yml"):
        try:
            parsed = yaml.safe_load(reader)
        except yaml.YAMLError as exc:
            raise ConfigParserError(str(exc)) from exc
    elif config_type == "json":
        try:
            parsed = json.loads(reader)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ConfigParserError(str(exc)) from exc
    elif config_type == "toml":
        try:
            parsed = tomllib.loads(reader.decode("utf-8") if isinstance(reader, bytes) else reader)
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise ConfigParserError(str(exc)) from exc
    else:
        raise errors.UnsupportedConfigError(config_type)

    if parsed is None:
        parsed = {}
    if not isinstance(parsed, Mapping):
        raise ConfigParserError("configuration root must be a mapping")

    data.update(parsed)
    return data
