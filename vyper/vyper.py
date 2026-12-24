from __future__ import annotations

import argparse
import logging
import os
import pathlib
import pprint
from collections.abc import Callable, KeysView, Mapping, Sequence
from contextlib import suppress
from typing import Any

from . import constants, errors, remote, util, watch

log = logging.getLogger("vyper")


class Vyper:
    """Vyper is a prioritized configuration registry. It maintains a set of
    configuration sources, fetches values to populate those, and provides
    them according to the source's priority.
    The priority of the sources is the following:
        1. overrides
        2. args
        3. env. variables
        4. config file
        5. key/value store
        6. defaults

    For example, if values from the following sources were loaded:

    defaults: {
        "secret": "",
        "user": "default",
        "endpoint": "https://localhost"
        }

    config: {
        "user": "root"
        "secret": "defaultsecret"
        }

    env: {
        "secret": "somesecretkey"
        }

    The resulting config will have the following values:
        {
            "secret": "somesecretkey",
            "user": "root",
            "endpoint": "https://localhost"
        }
    """

    def __init__(self, config_name: str = "config", key_delimiter: str = ".") -> None:
        # Delimiter that separates a list of keys
        # used to access a nested value in one go.
        self._key_delimiter = key_delimiter

        # A set of paths to look for the config file in.
        self._config_paths: list[pathlib.Path] = []

        # A set of remote providers to search for the configuration.
        self._remote_providers: list[remote.RemoteProvider] = []

        # Name of file to look for inside the path.
        self._config_name = config_name
        self._config_file = ""
        self._config_type = ""
        self._env_prefix = ""

        self._automatic_env_applied = False
        self._env_key_replacer: tuple[str, str] | None = None

        self._aliases: dict[str, str] = {}
        self._override: dict[str, Any] = {}
        self._args: dict[str, Any] = {}
        self._env: dict[str, Any] = {}
        self._config: dict[str, Any] = {}
        self._kvstore: dict[str, Any] = {}
        self._defaults: dict[str, Any] = {}

        self._on_config_change: Callable[[], None] | None = None
        self._on_remote_config_change: Callable[[Any], None] | None = None

        self.parse_argv_disabled = False

    def on_config_change(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self._on_config_change = lambda: func(*args, **kwargs)

    def watch_config(self) -> None:
        config_file = self._get_config_file()
        watcher = watch.get_watcher(config_file, self)
        watcher.start()

    def set_config_file(self, file_: str) -> None:
        """Explicitly define the path, name and extension of the config file
        Vyper will use this and not check any of the config paths.
        """
        self._config_file = file_

    def set_env_prefix(self, prefix: str) -> None:
        """Define a prefix that ENVIRONMENT variables will use.
        e.g. if your prefix is "spf", the env registry will look
        for env. variables that start with "SPF_"
        """
        self._env_prefix = prefix

    def _merge_with_env_prefix(self, key: str) -> str:
        if self._env_prefix != "":
            return f"{self._env_prefix}_{key}".upper()
        return key.upper()

    def _get_env(self, key: str) -> str | None:
        """Wrapper around os.getenv() which replaces characters
        in the original key. This allows env vars which have different keys
        than the config object keys.
        """
        if self._env_key_replacer is not None:
            key = key.replace(*self._env_key_replacer)
        return os.getenv(key)

    def config_file_used(self) -> str:
        """Return the file used to populate the config registry."""
        return self._config_file

    def add_config_path(self, path: str | os.PathLike[str]) -> None:
        """Add a path for Vyper to search for the config file in.
        Can be called multiple times to define multiple search paths.
        """
        abspath = util.abs_pathify(path)
        if abspath is None:
            return
        if abspath not in self._config_paths:
            log.info("Adding %s to paths to search", abspath)
            self._config_paths.append(abspath)

    def add_remote_provider(self, provider: str, client: Any, path: str) -> None:
        """Adds a remote configuration source.
        Remote Providers are searched in the order they are added.
        provider is a string value, "etcd", "consul" and "zookeeper" are
        currently supported.
        client is a client object
        path is the path in the k/v store to retrieve configuration
        To retrieve a config file called myapp.json from /configs/myapp.json
        you should set path to /configs and set config name (set_config_name)
        to "myapp"
        """
        if provider not in constants.SUPPORTED_REMOTE_PROVIDERS:
            raise errors.UnsupportedRemoteProviderError(provider)

        host = ""
        if provider == "etcd":
            host = f"{client.protocol}://{client.host}:{client.port}"
        elif provider == "consul":
            host = f"{client.http.scheme}://{client.http.host}:{client.http.port}"
        elif provider == "zookeeper":
            host = ",".join(f"{node[0]}:{node[1]}" for node in client.hosts)

        log.info("Adding %s:%s to remote provider list", provider, host)

        rp = remote.RemoteProvider(provider, client, path, self)
        if not self._provider_path_exists(rp):
            self._remote_providers.append(rp)

    def _provider_path_exists(self, rp: remote.RemoteProvider) -> bool:
        return any(provider.path == rp.path for provider in self._remote_providers)

    def _search_dict(self, d: Mapping[str, Any], keys: Sequence[str]) -> Any:
        if not keys:
            return d
        for key in keys:
            val = self._find_insensitive(key, d)
            if val is not None and not isinstance(val, dict):
                return val
            elif val:
                return self._search_dict(val, keys[1::])
            else:
                return None

    def get(self, key: str) -> Any:
        """Vyper is essentially repository for configurations.
        `get` can retrieve any value given the key to use.
        `get` has the behavior of returning the value associated with the first
        place from where it is set. Viper will check in the following order:
        override, arg, env, config file, key/value store, default.
        """
        path = key.split(self._key_delimiter)

        lowercase_key = key.lower()
        val = self._find(lowercase_key)

        if val is None:
            source = self._find(path[0].lower())
            if source is not None and isinstance(source, dict):
                val = self._search_dict(source, path[1::])

        if val is None:
            return None

        return val

    def get_string(self, key: str) -> str:
        val = self.get(key)
        return str(val) if val is not None else ""

    def get_bool(self, key: str) -> bool:
        val = self.get(key)
        if isinstance(val, str) and val.lower() == "false":
            return False
        return bool(val)

    def get_int(self, key: str) -> int:
        val = self.get(key)
        return int(val) if val is not None else 0

    def get_float(self, key: str) -> float:
        val = self.get(key)
        return float(val) if val is not None else 0.0

    def get_bytes(self, key: str) -> bytes:
        val = self.get(key)
        return str(val).encode("utf-8") if val is not None else b""

    def sub(self, key: str) -> Vyper | None:
        """Returns new Vyper instance representing a sub tree of this instance."""
        subv = Vyper()
        data = self.get(key)
        if isinstance(data, dict):
            subv._config = data
            return subv
        return None

    def unmarshall_key(self, key: str, cls: type[Any]) -> None:
        """Takes a single key and unmarshalls it into a class."""
        setattr(cls, key, self.get(key))

    def unmarshall(self, cls: type[Any]) -> type[Any]:
        """Unmarshalls the config into a class. Make sure that the tags on
        the attributes of the class are properly set.
        """
        for k, v in self.all_settings().items():
            setattr(cls, k, v)

        return cls

    def bind_args(self, parser: argparse.ArgumentParser | Mapping[str, Any]) -> None:
        if isinstance(parser, argparse.ArgumentParser):
            self._bind_parser_values(parser)
        else:
            self.bind_arg_values(parser)

    def bind_arg(self, key: str, arg: Any) -> None:
        self.bind_arg_value(key, arg)

    def _parse_args(self, parser: argparse.ArgumentParser, overrides: Sequence[str] | None = None) -> dict[str, Any]:
        if overrides:
            return vars(parser.parse_args(overrides))
        if not self.parse_argv_disabled:
            return vars(parser.parse_args())
        return vars(parser.parse_args([]))

    def _bind_parser_values(self, parser: argparse.ArgumentParser, overrides: Sequence[str] | None = None) -> None:
        # method mostly for testing, use bind_args()
        args = self._parse_args(parser, overrides)
        defaults = {k: parser.get_default(k) for k in args}

        for k, v in defaults.items():
            self.set_default(k, v)
            if args[k] != defaults[k]:
                self.bind_arg(k, args[k])

    def bind_arg_values(self, args: Mapping[str, Any]) -> None:
        for k, v in args.items():
            with suppress(ValueError):
                self.bind_arg_value(k, v)

    def bind_arg_value(self, key: str, arg: Any) -> None:
        if arg is None:
            raise ValueError(f"arg for {key} is None")

        self._args[key.lower()] = arg

    def bind_env(self, *input_: str) -> str | None:
        """Binds a Vyper key to a ENV variable.
        ENV variables are case sensitive.
        If only a key is provided, it will use the env key matching the key,
        uppercased.
        `env_prefix` will be used when set when env name is not provided.
        """
        if len(input_) == 0:
            return "bind_env missing key to bind to"

        key = input_[0].lower()

        env_key = self._merge_with_env_prefix(key) if len(input_) == 1 else input_[1]

        self._env[key] = env_key

        if self._key_delimiter in key:
            parts = input_[0].split(self._key_delimiter)
            env_info: dict[str, Any] = {"path": parts[1:-1], "final_key": parts[-1], "env_key": env_key}

            if self._env.get(parts[0]) is None:
                self._env[parts[0]] = [env_info]
            else:
                self._env[parts[0]].append(env_info)

        return None

    def _find_real_key(self, key: str, source: Mapping[str, Any]) -> str | None:
        return next((real for real in source if real.lower() == key.lower()), None)

    def _find_insensitive(self, key: str, source: Mapping[str, Any]) -> Any:
        real_key = self._find_real_key(key, source)
        return source.get(real_key) if real_key is not None else None

    def _set_insensitive(self, key: str, val: Any, source: dict[str, Any] | None) -> bool:
        if source:
            real_key = self._find_real_key(key, source)
            if real_key is None:
                msg = f"No case insensitive variant of {key} found."
                raise KeyError(msg)

            source[real_key] = val
            return True
        return False

    def _find(self, key: str) -> Any:
        """Given a key, find the value
        Vyper will check in the following order:
        override, arg, env, config file, key/value store, default
        Vyper will check to see if an alias exists first.
        """
        key = self._real_key(key)

        # OVERRIDES
        val = self._override.get(key)
        if val is not None:
            log.debug("%s found in override: %s", key, val)
            return val

        # ARGS
        val = self._args.get(key)
        if val is not None:
            log.debug("%s found in args: %s", key, val)
            return val

        # ENVIRONMENT VARIABLES
        if self._automatic_env_applied:
            # even if it hasn't been registered, if `automatic_env` is used,
            # check any `get` request

            # Find "as-is"
            val = self._get_env(self._merge_with_env_prefix(key))
            # Find nested
            if val is None and "." in key:
                val = self._get_env(self._merge_with_env_prefix(key.replace(".", "_")))

            if val is not None:
                log.debug("%s found in environment: %s", key, val)
                return val

        env_key = self._find_insensitive(key, self._env)
        log.debug("Looking for %s in env", key)
        if isinstance(env_key, list):
            parent = self._find_insensitive(key, self._config)
            found_in_env = False
            log.debug("Found env key parent %s: %s", key, parent)

            for item in env_key:
                log.debug("%s registered as env var parent %s:", key, item["env_key"])
                val = self._get_env(item["env_key"])

                if val is not None:
                    log.debug("%s found in environment: %s", item["env_key"], val)
                    temp = parent
                    for path in item["path"]:
                        real_key = self._find_real_key(path, temp)
                        temp = temp[real_key]

                    if self._set_insensitive(item["final_key"], val, temp):
                        found_in_env = True
                else:
                    log.debug("%s env value unset", item["env_key"])

            if found_in_env:
                return parent

        elif env_key is not None:
            log.debug("%s registered as env var: %s", key, env_key)
            val = self._get_env(env_key)
            if val is not None:
                log.debug("%s found in environment: %s", env_key, val)
                return val
            log.debug("%s env value unset", env_key)

        # CONFIG FILE
        val = self._find_insensitive(key, self._config)
        if val is not None:
            log.debug("%s found in config: %s", key, val)
            return val

        # Test for nested config parameter
        if self._key_delimiter in key:
            path = key.split(self._key_delimiter)

            source = self._find(path[0])
            if source is not None and isinstance(source, dict):
                val = self._search_dict(source, path[1::])
                if val is not None:
                    log.debug("%s found in nested config: %s", key, val)
                    return val

        # KEY/VALUE STORE
        val = self._kvstore.get(key)
        if val is not None:
            log.debug("%s found in key/value store: %s", key, val)
            return val

        # DEFAULTS
        val = self._find_in_defaults(key)
        if val is not None:
            return val

        return None

    def _find_in_defaults(self, key: str) -> Any:
        val = self._find_insensitive(key, self._defaults)
        if val is not None:
            return val

        if self._key_delimiter in key:
            path = key.split(self._key_delimiter)
            source = self._find_in_defaults(path[0])
            if source is not None and isinstance(source, dict):
                val = self._search_dict(source, path[1::])
                if val is not None:
                    return val

        return None

    def is_set(self, key: str) -> bool:
        """Check to see if the key has been set in any of the data locations."""
        path = key.split(self._key_delimiter)

        lower_case_key = key.lower()
        val = self._find(lower_case_key)

        if val is None:
            source = self._find(path[0].lower())
            if source is not None and isinstance(source, dict):
                val = self._search_dict(source, path[1::])

        return val is not None

    def automatic_env(self) -> None:
        """Have Vyper check ENV variables for all keys set in
        config, default & args.
        """
        self._automatic_env_applied = True

    def set_env_key_replacer(self, old: str, new: str) -> None:
        """Sets the strings.Replacer on the Vyper object.
        Useful for mapping an environment variable to a key that does
        not match it.
        """
        self._env_key_replacer = old, new

    def register_alias(self, alias: str, key: str) -> None:
        """Aliases provide another accessor for the same key.
        This enables one to change a name without breaking the application.
        """
        alias = alias.lower()
        key = key.lower()
        if alias != key and alias != self._real_key(key):
            existing = self._aliases.get(alias)

            if existing is None:
                # if we alias something that exists in one of the dicts to
                # another name, we'll never be able to get that value using the
                # original name, so move the config value to the new _real_key.
                val = self._config.get(alias)
                if val:
                    self._config.pop(alias)
                    self._config[key] = val
                val = self._kvstore.get(alias)
                if val:
                    self._kvstore.pop(alias)
                    self._kvstore[key] = val
                val = self._defaults.get(alias)
                if val:
                    self._defaults.pop(alias)
                    self._defaults[key] = val
                val = self._override.get(alias)
                if val:
                    self._override.pop(alias)
                    self._override[key] = val

                self._aliases[alias] = key
        else:
            log.warning("Creating circular reference alias %s %s %s", alias, key, self._real_key(key))

    def _real_key(self, key: str) -> str:
        new_key = self._aliases.get(key)
        if new_key is not None:
            return self._real_key(new_key)
        return key

    def in_config(self, key: str) -> Any:
        """Check to see if the given key (or an alias) is in the config file."""
        # if the requested key is an alias, then return the proper key
        key = self._real_key(key)

        return self._config.get(key)

    def set_default(self, key: str, value: Any) -> None:
        """Set the default value for this key.
        Default only used when no value is provided by the user via
        arg, config or env.
        """
        k = self._real_key(key.lower())
        self._defaults[k] = value

    def set(self, key: str, value: Any) -> None:
        """Sets the value for the key in the override register.
        Will be used instead of values obtained via
        args, config file, env, defaults or key/value store.
        """
        k = self._real_key(key.lower())
        self._override[k] = value

    def read_in_config(self) -> dict[str, Any]:
        """Vyper will discover and load the configuration file from disk
        and key/value stores, searching in one of the defined paths.
        """
        log.info("Attempting to read in config file")
        config_file = self._require_config_file()
        config_type = self._get_config_type()
        if config_type not in constants.SUPPORTED_EXTENSIONS:
            raise errors.UnsupportedConfigError(config_type)

        with open(config_file, encoding="utf-8") as fp:
            f = fp.read()

        config: dict[str, Any] = {}
        self._unmarshall_reader(f, config)
        self._config = config

        return self._config

    def merge_in_config(self) -> None:
        log.info("Attempting to merge in config file")
        config_file = self._require_config_file()
        config_type = self._get_config_type()
        if config_type not in constants.SUPPORTED_EXTENSIONS:
            raise errors.UnsupportedConfigError(config_type)

        with open(config_file, encoding="utf-8") as fp:
            f = fp.read()

        self.merge_config(f)

    def read_config(self, f: str | bytes | Mapping[str, Any]) -> None:
        """Vyper will read a configuration file, setting existing keys to
        `None` if the key does not exist in the file.
        """
        self._unmarshall_reader(f, self._config)

    def merge_config(self, f: str | bytes | Mapping[str, Any]) -> None:
        if self._config is None:
            self._config = {}

        cfg: dict[str, Any] = {}
        self._unmarshall_reader(f, cfg)

        self._merge_dicts(cfg, self._config)

    def _merge_dicts(self, src: Mapping[str, Any], target: dict[str, Any]) -> None:
        for k, v in src.items():
            if isinstance(v, dict) and k in target:
                self._merge_dicts(v, target[k])
            else:
                target[k] = v

    def read_remote_config(self) -> None:
        """Attempts to get configuration from a remote source
        and read it in the remote configuration registry.
        """
        self._get_key_value_config()

    def _unmarshall_reader(self, f: str | bytes | Mapping[str, Any], d: dict[str, Any]) -> dict[str, Any]:
        """Unmarshall a file into a `dict`."""
        return util.unmarshall_config_reader(f, d, self._get_config_type())

    def _get_key_value_config(self) -> None:
        """Retrieves the first found remote configuration."""
        for rp in self._remote_providers:
            val = self._get_remote_config(rp)
            self._kvstore = val
            return

        raise errors.RemoteConfigError("No Files Found")

    def _get_remote_config(self, provider: remote.RemoteProvider) -> dict[str, Any]:
        reader = provider.get()
        self._unmarshall_reader(reader, self._kvstore)
        return self._kvstore

    def on_remote_config_change(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        self._on_remote_config_change = lambda x: func(*args, **kwargs)

        for rp in self._remote_providers:
            rp.add_listener(self._on_remote_config_change)
            return None

    def watch_remote_config(self) -> None:
        for rp in self._remote_providers:
            rp.add_listener()
            return None
        raise errors.RemoteConfigError("No Files Found")

    def all_keys(self, uppercase_keys: bool = False) -> KeysView[str]:
        """Return all keys regardless where they are set."""
        d: dict[str, dict[str, Any]] = {}

        for k in self._override:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._args:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._env:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._config:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._kvstore:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._defaults:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        for k in self._aliases:
            d[k.upper() if uppercase_keys else k.lower()] = {}

        return d.keys()

    def all_settings(self, uppercase_keys: bool = False) -> dict[str, Any]:
        """Return all settings as a `dict`."""
        d: dict[str, Any] = {}

        for k in self.all_keys(uppercase_keys):
            d[k] = self.get(k)

        return d

    def set_config_name(self, name: str) -> None:
        """Name for the config file. Does not include extension."""
        self._config_name = name
        self._config_file = ""

    def set_config_type(self, type_: str) -> None:
        """Sets the type of the configuration returned by the
        remote source, e.g. "json".
        """
        self._config_type = type_.lower()

    def _get_config_type(self) -> str:
        if self._config_type != "":
            return self._config_type

        _, ext = os.path.splitext(self._get_config_file())
        return ext[1:].lower()

    def _get_config_file(self) -> str:
        if self._config_file == "":
            try:
                cf = self._find_config_file()
                self._config_file = cf
            except errors.ConfigFileNotFoundError:
                return ""

        return self._config_file

    def _require_config_file(self) -> str:
        if self._config_file == "":
            self._config_file = self._find_config_file()

        return self._config_file

    def _search_in_path(self, path: str | os.PathLike[str]) -> str:
        log.debug("Searching for config in: %s", path)
        base = pathlib.Path(path)

        extensions = list(constants.SUPPORTED_EXTENSIONS)
        if self._config_type in constants.SUPPORTED_EXTENSIONS:
            # When a config type is set explicitly, prefer it over the default
            # extension order. Treat yaml and yml as aliases of each other.
            extensions = [self._config_type]
            if self._config_type == "yaml":
                extensions.append("yml")
            elif self._config_type == "yml":
                extensions.append("yaml")

        for ext in extensions:
            full_path = base / f"{self._config_name}.{ext}"
            log.debug("Checking for %s", full_path)
            if util.exists(full_path):
                log.debug("Found: %s", full_path)
                return str(full_path)

        return ""

    def _find_config_file(self) -> str:
        """Search all `config_paths` for any config file.
        Returns the first path that exists (and is a config file).
        """
        log.info("Searching for config in: %s", ", ".join(str(p) for p in self._config_paths))

        for cp in self._config_paths:
            f = self._search_in_path(cp)
            if f != "":
                return f

        raise errors.ConfigFileNotFoundError(self._config_name, self._config_paths)

    def debug(self) -> None:  # pragma: no cover
        """Prints all configuration registries for debugging purposes."""

        print("Aliases:")
        pprint.pprint(self._aliases)
        print("Override:")
        pprint.pprint(self._override)
        print("Args:")
        pprint.pprint(self._args)
        print("Env:")
        pprint.pprint(self._env)
        print("Config:")
        pprint.pprint(self._config)
        print("Key/Value Store:")
        pprint.pprint(self._kvstore)
        print("Defaults:")
        pprint.pprint(self._defaults)
