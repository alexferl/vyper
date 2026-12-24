# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-23

### Added

- Full type hints across the public API, enforced with mypy's `disallow_untyped_defs`.
- Tests for the parsers, remote provider wiring, watcher event handling, error messages, and UTF-8 config files.
- uv, hatchling, ruff, coverage configuration, and pre-commit hooks.
- GitHub Actions workflows for tests, linting, pre-commit, CodeQL, and dependency auditing.
- Dependabot configuration for uv, GitHub Actions, and pre-commit.
- A PyPI trusted publishing workflow triggered by version tags.
- Optional `consul`, `etcd`, and `zookeeper` dependency extras for remote providers.

### Changed

- Minimum supported Python version is now 3.11.
- Migrated from pipenv, setuptools, black, and pytest to uv, hatchling, ruff, mypy, and unittest.
- TOML files are parsed with the standard library `tomllib`; the `toml` dependency was removed.
- `set_config_type()` now accepts case-insensitive values such as `"YAML"`.
- Config files are opened with an explicit UTF-8 encoding.
- `read_in_config()` keeps the previous configuration when parsing a new file fails.
- YAML and JSON configuration roots must be mappings.
- Dependencies updated, including PyYAML 6.0.5, watchdog 7.1.1, kazoo 2.11.0, and Flask 3.1.3.

### Fixed

- Config file discovery now honors the type set with `set_config_type()` (fixes #45).
- Missing config files now raise `ConfigFileNotFoundError` instead of `UnsupportedConfigError` (fixes #27).
- `get_bytes()` now returns bytes instead of raising `AttributeError`.
- `RemoteProvider.provider`, `.client`, and `.path` no longer recurse infinitely.
- Missing or unknown remote providers now raise clear errors.
- YAML parsing no longer double-parses documents that are already mappings.

### Security

- YAML continues to use `yaml.safe_load`, and unsafe tags are rejected.
- Configuration file reads use an explicit UTF-8 encoding instead of the process locale.
- Invalid configuration roots are rejected instead of being merged into the registry.
- Optional remote provider clients are no longer installed by default.

[2.0.0]: https://github.com/alexferl/vyper/compare/v1.2.1...v2.0.0
