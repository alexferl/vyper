import pathlib
import tempfile
import unittest

from vyper import errors, util


class TestUtil(unittest.TestCase):
    def test_abs_pathify(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(pathlib.Path(root).resolve(), util.abs_pathify(root))

    def test_exists(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            path = pathlib.Path(root) / "file"
            self.assertFalse(util.exists(path))
            path.touch()
            self.assertTrue(util.exists(path))

    def test_unmarshall_yaml(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader("name: steve", {}, "yaml"))
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader("name: steve", {}, "YAML"))

    def test_unmarshall_yml(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader("name: steve", {}, "yml"))

    def test_unmarshall_json(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader('{"name": "steve"}', {}, "json"))

    def test_unmarshall_toml(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader('name = "steve"', {}, "toml"))

    def test_unmarshall_mapping(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader({"name": "steve"}, {}, "yaml"))

    def test_unmarshall_bytes(self) -> None:
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader(b"name: steve", {}, "yaml"))
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader(b'{"name": "steve"}', {}, "json"))
        self.assertEqual({"name": "steve"}, util.unmarshall_config_reader(b'name = "steve"', {}, "toml"))

    def test_unmarshall_empty_yaml(self) -> None:
        self.assertEqual({}, util.unmarshall_config_reader("", {}, "yaml"))

    def test_unmarshall_non_mapping_root(self) -> None:
        with self.assertRaises(util.ConfigParserError):
            util.unmarshall_config_reader("- one\n- two\n", {}, "yaml")

    def test_unmarshall_invalid_yaml(self) -> None:
        with self.assertRaises(util.ConfigParserError):
            util.unmarshall_config_reader("name: [unterminated", {}, "yaml")

    def test_unmarshall_unsafe_yaml_tag(self) -> None:
        payload = "!!python/object/apply:os.system ['echo pwned']"
        with self.assertRaises(util.ConfigParserError):
            util.unmarshall_config_reader(payload, {}, "yaml")

    def test_unmarshall_invalid_json(self) -> None:
        with self.assertRaises(util.ConfigParserError):
            util.unmarshall_config_reader("{not json}", {}, "json")

    def test_unmarshall_invalid_toml(self) -> None:
        with self.assertRaises(util.ConfigParserError):
            util.unmarshall_config_reader("name = ", {}, "toml")

    def test_unmarshall_unsupported(self) -> None:
        with self.assertRaises(errors.UnsupportedConfigError):
            util.unmarshall_config_reader("name: steve", {}, "xml")
