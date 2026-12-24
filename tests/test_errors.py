import unittest

from vyper import errors


class TestErrors(unittest.TestCase):
    def test_config_file_not_found_error(self) -> None:
        err = errors.ConfigFileNotFoundError("config", ["/etc/app", "/tmp"])

        self.assertEqual("Config File config Not Found in /etc/app, /tmp", str(err))

    def test_remote_config_error(self) -> None:
        err = errors.RemoteConfigError("No Files Found")

        self.assertEqual("Remote Configuration Error No Files Found", str(err))

    def test_unsupported_config_error(self) -> None:
        err = errors.UnsupportedConfigError("xml")

        self.assertEqual("Unsupported Config Type xml", str(err))

    def test_unsupported_remote_provider_error(self) -> None:
        err = errors.UnsupportedRemoteProviderError("redis")

        self.assertEqual("Unsupported Remote Provider Type redis", str(err))
