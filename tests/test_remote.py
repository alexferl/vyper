import json
import tomllib
import unittest
from typing import Any, cast
from unittest import mock

import yaml

from vyper import errors, remote
from vyper.vyper import Vyper


class FakeBackend:
    def __init__(self) -> None:
        self.listeners: list[Any] = []

    def add_listener(self, cb: Any) -> None:
        self.listeners.append(cb)


class FakeProxy:
    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config
        self.backend = FakeBackend()
        self.requested_path: str | None = None

    def get_config(self, path: str) -> dict[str, Any]:
        self.requested_path = path
        return self._config


class TestRemoteProvider(unittest.TestCase):
    def setUp(self) -> None:
        self.v = Vyper()
        self.v.set_config_type("json")
        self.proxy = FakeProxy({"hello": "world"})
        configure_patcher = mock.patch("vyper.remote.Proxy.configure", return_value=self.proxy)
        self.configure = configure_patcher.start()
        self.addCleanup(configure_patcher.stop)

    def test_properties(self) -> None:
        rp = remote.RemoteProvider("etcd", "client", "/config.json", self.v)

        self.assertEqual("etcd", rp.provider)
        self.assertEqual("client", rp.client)
        self.assertEqual("/config.json", rp.path)
        self.assertEqual("/config.json", self.proxy.requested_path)

    def test_configure(self) -> None:
        remote.RemoteProvider("consul", "client", "/config.json", self.v)

        self.configure.assert_called_once_with(
            "distconfig.backends.consul.ConsulBackend",
            client="client",
            parser=json.loads,
        )

    def test_get_json(self) -> None:
        rp = remote.RemoteProvider("etcd", "client", "/config.json", self.v)

        self.assertEqual({"hello": "world"}, json.loads(cast(str, rp.get())))

    def test_get_toml(self) -> None:
        self.v.set_config_type("toml")
        rp = remote.RemoteProvider("etcd", "client", "/config.toml", self.v)

        self.assertEqual({"hello": "world"}, rp.get())

    def test_parser_yaml(self) -> None:
        self.v.set_config_type("yaml")
        remote.RemoteProvider("etcd", "client", "/config.yaml", self.v)

        self.assertIs(yaml.safe_load, self.configure.call_args.kwargs["parser"])

    def test_parser_toml(self) -> None:
        self.v.set_config_type("toml")
        remote.RemoteProvider("etcd", "client", "/config.toml", self.v)

        self.assertIs(tomllib.loads, self.configure.call_args.kwargs["parser"])

    def test_invalid_config_type(self) -> None:
        v = Vyper()

        with self.assertRaises(errors.UnsupportedConfigError):
            remote.RemoteProvider("etcd", "client", "/config.json", v)

    def test_unknown_provider(self) -> None:
        with self.assertRaises(errors.UnsupportedRemoteProviderError):
            remote.RemoteProvider("unknown", "client", "/config.json", self.v)

    def test_add_listener_with_callback(self) -> None:
        rp = remote.RemoteProvider("etcd", "client", "/config.json", self.v)
        cb = mock.Mock()

        rp.add_listener(cb)

        self.assertEqual([cb], self.proxy.backend.listeners)

    def test_add_listener_defaults_to_update_kvstore(self) -> None:
        rp = remote.RemoteProvider("etcd", "client", "/config.json", self.v)

        rp.add_listener()

        self.assertEqual([rp._update_kvstore], self.proxy.backend.listeners)

    def test_update_kvstore(self) -> None:
        rp = remote.RemoteProvider("etcd", "client", "/config.json", self.v)
        rp._update_kvstore({"hello": "world"})

        self.assertEqual({"hello": "world"}, self.v._kvstore)
