from __future__ import annotations

import json
import tomllib
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import yaml
from distconfig import Proxy

from . import constants, errors

if TYPE_CHECKING:
    from .vyper import Vyper

PROVIDER_TYPE: dict[str, str] = {
    "consul": "distconfig.backends.consul.ConsulBackend",
    "etcd": "distconfig.backends.etcd.EtcdBackend",
    "zookeeper": "distconfig.backends.zookeeper.ZooKeeperBackend",
}


class RemoteProvider:
    def __init__(self, provider: str, client: Any, path: str, v: Vyper) -> None:
        self.v = v
        self._provider = provider
        self._client = client
        self.path = path

        config_type = self.v._config_type
        if config_type == "" or config_type not in constants.SUPPORTED_EXTENSIONS:
            raise errors.UnsupportedConfigError(config_type)
        self.config_type = config_type

        proxy_provider = PROVIDER_TYPE.get(provider)
        if proxy_provider is None:
            raise errors.UnsupportedRemoteProviderError(provider)

        self.proxy = Proxy.configure(proxy_provider, client=client, parser=self._get_parser())
        self.config: dict[str, Any] = self.proxy.get_config(path)

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def client(self) -> Any:
        return self._client

    def _get_parser(self) -> Callable[[str], Any]:
        if self.config_type == "json":
            return json.loads
        if self.config_type in ("yaml", "yml"):
            return yaml.safe_load
        if self.config_type == "toml":
            return tomllib.loads
        raise errors.UnsupportedConfigError(self.config_type)

    def get(self) -> str | dict[str, Any]:
        data = dict(self.config.items())

        if self.config_type != "toml":
            return json.dumps(data)
        return data

    def add_listener(self, cb: Callable[..., Any] | None = None) -> None:
        if cb is not None:
            self.proxy.backend.add_listener(cb)
        else:
            self.proxy.backend.add_listener(self._update_kvstore)

    def _update_kvstore(self, e: Any) -> None:
        self.v._kvstore = e
