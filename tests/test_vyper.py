import argparse
import json
import os
import shutil
import tempfile
import unittest
from collections.abc import Callable
from typing import Any

import vyper
from vyper import errors, util

yaml_duplicate_in_nested = """
sweet:
  home:
    alabama: yeap
  job:
    alabama: noway
"""

yaml_example = """Hacker: true
name: steve
pets:
    count: 0
    names: []
    preferred_veterinarian: ''
hobbies:
- skateboarding
- snowboarding
- go
clothing:
  jacket: leather
  trousers: denim
  pants:
    size: large
age: 35
eyes : brown
beard: true"""

toml_example = """title = "TOML Example"
[owner]
organization = "MongoDB"
Bio = "MongoDB Chief Developer Advocate & Hacker at Large"
dob = 1979-05-27T07:32:00Z # First class dates? Why not?"""

json_example = {
    "id": "0001",
    "type": "donut",
    "name": "Cake",
    "ppu": 0.55,
    "batters": {
        "batter": [
            {"type": "Regular"},
            {"type": "Chocolate"},
            {"type": "Blueberry"},
            {"type": "Devil's Food"},
        ]
    },
    "icings": {
        "regular": {"types": ["plain", "glazed"]},
        "premium": {"types": ["passionfruit", "chocolate"]},
    },
    "ingredients": {
        "batter": {
            "Regular": {
                "eggs": 2,
            }
        }
    },
}

json_camel_case_example = {
    "Id": "0001",
    "Type": "donut",
    "Name": "Cake",
    "PPU": 0.55,
    "Batters": {
        "Batter": [
            {"Type": "Regular"},
            {"Type": "Chocolate"},
            {"Type": "Blueberry"},
            {"Type": "Devil's Food"},
        ],
    },
    "Prices": [
        "0.42",
        "0.82",
    ],
    "Icings": {
        "Regular": {"Types": ["plain", "glazed"]},
        "Premium": {"Types": ["passionfruit", "chocolate"]},
    },
}


class TestVyper(unittest.TestCase):
    def setUp(self) -> None:
        self._original_cwd = os.getcwd()
        self._original_environ = os.environ.copy()
        self.v = vyper.Vyper()
        self.v.parse_argv_disabled = True

    def tearDown(self) -> None:
        os.chdir(self._original_cwd)
        os.environ.clear()
        os.environ.update(self._original_environ)

    def _init_configs(self) -> None:
        self.v.set_config_type("yaml")
        self.v._unmarshall_reader(yaml_example, self.v._config)

        self.v.set_config_type("json")
        r = json.dumps(json_example)
        self.v._unmarshall_reader(r, self.v._config)

        self.v.set_config_type("toml")
        self.v._unmarshall_reader(toml_example, self.v._config)

    def _init_yaml(self) -> None:
        self.v.set_config_type("yaml")
        self.v._unmarshall_reader(yaml_example, self.v._config)

    def _init_json(self, fixture: dict[str, Any] | None = None) -> None:
        self.v.set_config_type("json")
        r = json.dumps(fixture or json_example)
        self.v._unmarshall_reader(r, self.v._config)

    def _init_toml(self) -> None:
        self.v.set_config_type("toml")
        self.v._unmarshall_reader(toml_example, self.v._config)

    def _init_dirs(self) -> tuple[str, str, Callable[[], None]]:
        test_dirs = ["a a", "b", "D_"]
        config = "improbable"
        root = tempfile.mkdtemp()

        def cleanup() -> None:
            shutil.rmtree(root, ignore_errors=True)

        os.chdir(root)

        for dir_ in test_dirs:
            os.mkdir(dir_, 0o0750)

            f = f"{config}.toml"
            flags = os.O_WRONLY | os.O_CREAT
            rel_path = f"{dir_}/{f}"
            abs_file_path = os.path.join(root, rel_path)
            with os.fdopen(os.open(abs_file_path, flags, 0o0640), "w") as fp:
                fp.write(f'key = "value is {dir_}"\n')

        return root, config, cleanup

    def test_basics(self) -> None:
        self.v.set_config_file("/tmp/config.yaml")
        self.assertEqual("/tmp/config.yaml", self.v._get_config_file())

    def test_default(self) -> None:
        self.v.set_default("age", 45)
        self.assertEqual(45, self.v.get("age"))

        self.v.set_default("clothing.jacket", "slacks")
        self.assertEqual("slacks", self.v.get("clothing.jacket"))

    def test_unmarshalling(self) -> None:
        self.v.set_config_type("yaml")
        self.v._unmarshall_reader(yaml_example, self.v._config)
        self.assertTrue(self.v.in_config("name"))
        self.assertFalse(self.v.in_config("state"))
        self.assertEqual("steve", self.v.get("name"))
        self.assertEqual(35, self.v.get("age"))

    def test_yaml_duplication_nested(self) -> None:
        self.v.set_config_type("yaml")
        self.v._unmarshall_reader(yaml_duplicate_in_nested, self.v._config)
        self.assertEqual("yeap", self.v.get("sweet.home.alabama"))
        self.assertEqual("noway", self.v.get("sweet.job.alabama"))

    def test_override(self) -> None:
        self.v.set("age", 40)
        self.assertEqual(40, self.v.get("age"))

    def test_bind_args(self) -> None:
        arg_set = argparse.ArgumentParser()

        test_values = {"host": "localhost", "port": "6060", "endpoint": "/public"}

        for name, value in test_values.items():
            arg_set.add_argument("--" + name, default=value)

        self.v.bind_args(arg_set)

        for name, value in test_values.items():
            self.assertEqual(self.v.get(name), value)

    def test_bind_arg(self) -> None:
        arg_set = argparse.ArgumentParser()
        arg_set.add_argument("--testflag", default="testing")
        args = arg_set.parse_known_args()

        self.v.bind_arg("testvalue", vars(args[0])["testflag"])

        self.assertEqual("testing", self.v.get("testvalue"))

    def test_args_with_value(self) -> None:
        fp = argparse.ArgumentParser()
        fp.add_argument("--app-name", type=str, help="Application and process name")
        fp.add_argument(
            "--env",
            type=str,
            choices=["dev", "pre-prod", "prod"],
            help="Application env (default %(default)s)",
        )
        self.v._bind_parser_values(fp, ["--app-name=cmd-app", "--env=prod"])
        self.assertEqual("cmd-app", self.v.get("app_name"))
        self.assertEqual("prod", self.v.get("env"))

    def test_args_with_bad_value(self) -> None:
        p = argparse.ArgumentParser()
        p.add_argument("--app-name", type=str, help="Application and process name")
        p.add_argument(
            "--env",
            type=str,
            choices=["dev", "pre-prod", "prod"],
            help="Application env",
        )
        # Setting a value flag which is not in the choices list should raise a system error
        # Help will be shown in cmd to see how to use the flag.
        with self.assertRaises(SystemExit):
            self.v._bind_parser_values(p, ["--app-name=cmd-app", "--env=not-in-the-list"])

    def test_args_override(self) -> None:
        # Yaml config
        self.v.set_config_type("yaml")
        self.v._unmarshall_reader("yaml_param: from_yaml", self.v._config)

        # Overrides
        self.v.set("overrides_param", "from_overrides")
        self.assertEqual("from_overrides", self.v.get("overrides_param"))

        # Default
        self.v.set_default("default_param", "from_default")
        self.assertEqual("from_default", self.v.get("default_param"))

        p = argparse.ArgumentParser()
        p.add_argument("--yaml-param", type=str)
        p.add_argument("--overrides-param", type=str, default="override_arg")
        p.add_argument("--default-param", type=str)
        p.add_argument("--default-param-arg", type=str, default="default_from_arg")

        self.v._bind_parser_values(p, ["--yaml-param=from_flags", "--default-param=from_flags"])

        self.assertEqual("from_flags", self.v.get("yaml_param"))
        self.assertEqual("from_overrides", self.v.get("overrides_param"))
        self.assertEqual("from_flags", self.v.get("default_param"))
        self.assertEqual("default_from_arg", self.v.get("default_param_arg"))

    def test_default_post(self) -> None:
        self.assertNotEqual("NYC", self.v.get("state"))
        self.v.set_default("state", "NYC")
        self.assertEqual("NYC", self.v.get("state"))

    def test_nested_default_post(self) -> None:
        self._init_yaml()
        self.assertTrue(self.v.is_set("clothing"))
        self.assertFalse(self.v.is_set("clothing.gloves"))
        self.assertNotEqual("leather", self.v.get("clothing.gloves"))
        self.v.set_default("clothing.gloves", "leather")
        self.assertEqual("leather", self.v.get("clothing.gloves"))

    def test_aliases(self) -> None:
        self.v.register_alias("years", "age")
        self.v.set("years", 45)
        self.assertEqual(45, self.v.get("age"))

    def test_alias_in_config_file(self) -> None:
        # the config file specifies "beard". If we make this an alias for
        # "hasbeard", we still want the old config file to work with beard.
        self._init_yaml()
        self.v.register_alias("hasbeard", "beard")
        self.assertEqual(True, self.v.get("hasbeard"))
        self.assertEqual(True, self.v.get("beard"))
        self.v.set("hasbeard", False)
        self.assertEqual(False, self.v.get("hasbeard"))
        self.assertEqual(False, self.v.get("beard"))

    def test_yaml(self) -> None:
        self._init_yaml()
        self.assertEqual("steve", self.v.get("name"))

    def test_json(self) -> None:
        self._init_json()
        self.assertEqual("0001", self.v.get("id"))

    def test_toml(self) -> None:
        self._init_toml()
        self.assertEqual("TOML Example", self.v.get("title"))

    def test_env_override_default_subclass(self) -> None:
        os.environ["CLASS.KEY2"] = "newval2"

        self.v.set_default("class.key1", "val1")
        self.v.set_default("class.key2", "val2")
        self.v.set_default("class.key3", "val3")

        self.v.bind_env("class.key1")
        self.v.bind_env("class.key2")
        self.v.bind_env("class.key3")

        self.assertEqual("val1", self.v.get("class.key1"))

    def test_env(self) -> None:
        self._init_json()

        self.v.bind_env("id")
        self.v.bind_env("f", "FOOD")
        self.v.bind_env("icings.premium.types", "PREMIUM_ICINGS")

        os.environ["ID"] = "13"
        os.environ["FOOD"] = "apple"
        os.environ["NAME"] = "crunk"
        os.environ["PREMIUM_ICINGS"] = "Regular,Chocolate"

        self.assertEqual("13", self.v.get("id"))
        self.assertEqual("apple", self.v.get("f"))
        self.assertEqual("Cake", self.v.get("name"))

        self.assertEqual("Regular,Chocolate", self.v.get("icings.premium.types"))
        self.assertEqual("Regular,Chocolate", self.v.get("icings")["premium"]["types"])
        self.assertEqual("Regular,Chocolate", self.v.get("icings.premium")["types"])

        self.v.automatic_env()

        self.assertEqual("crunk", self.v.get("name"))

    def test_auto_env(self) -> None:
        self.v.automatic_env()
        os.environ["FOO_BAR"] = "13"
        self.assertEqual("13", self.v.get("foo_bar"))

    def test_auto_env_with_prefix(self) -> None:
        self.v.automatic_env()
        self.v.set_env_prefix("Baz")
        os.environ["BAZ_BAR"] = "13"
        self.assertEqual("13", self.v.get("bar"))

    def test_set_env_replacer(self) -> None:
        self.v.automatic_env()
        os.environ["REFRESH_INTERVAL"] = "30s"

        self.v.set_env_key_replacer("-", "_")

        self.assertEqual("30s", self.v.get("refresh-interval"))

    def test_all_keys(self) -> None:
        self._init_json()
        self.v.set("setkey", "setvalue")
        self.v.set_default("defaultkey", "defaultvalue")
        all_keys = [
            "batters",
            "name",
            "icings",
            "ppu",
            "type",
            "id",
            "setkey",
            "defaultkey",
            "ingredients",
        ]
        self.assertSetEqual(set(self.v.all_keys()), set(all_keys))

    def test_case_insensitive(self) -> None:
        self.v.set("Title", "Checking Case")
        self.assertEqual("Checking Case", self.v.get("tItle"))

        self._init_json(fixture=json_camel_case_example)
        self.assertEqual("0001", self.v.get("Id"))
        self.assertEqual(
            {
                "Batter": [
                    {"Type": "Regular"},
                    {"Type": "Chocolate"},
                    {"Type": "Blueberry"},
                    {"Type": "Devil's Food"},
                ],
            },
            self.v.get("batters"),
        )
        self.assertEqual(
            [
                "0.42",
                "0.82",
            ],
            self.v.get("prices"),
        )

    def test_aliases_of_aliases(self) -> None:
        self.v.register_alias("Foo", "Bar")
        self.v.register_alias("Bar", "Title")
        self.v.set("Foo", "Checking Case")

        self.assertEqual("Checking Case", self.v.get("Bar"))

    def test_recursive_aliases(self) -> None:
        self.v.register_alias("Baz", "Roo")
        self.v.register_alias("Roo", "baz")

    def test_unmarshall(self) -> None:
        self.v.set_default("port", 1313)
        self.v.set("name", "Steve")

        cls = type("MyClass", (), {})
        c = self.v.unmarshall(cls)

        self.assertEqual(c.name, self.v.get("name"))
        self.assertEqual(c.port, self.v.get("port"))

        self.v.set("port", 1234)
        c = self.v.unmarshall(cls)
        self.assertEqual(c.port, self.v.get("port"))

    def test_is_set(self) -> None:
        self.v.set_config_type("yaml")
        self.v.read_config(yaml_example)
        self.assertTrue(self.v.is_set("pets.count"))
        self.assertTrue(self.v.is_set("pets.names"))
        self.assertTrue(self.v.is_set("pets.preferred_veterinarian"))
        self.assertTrue(self.v.is_set("clothing.jacket"))
        self.assertFalse(self.v.is_set("clothing.jackets"))
        self.assertFalse(self.v.is_set("helloworld"))
        self.v.set("helloworld", "fubar")
        self.assertTrue(self.v.is_set("helloworld"))

    def test_dirs_search(self) -> None:
        root, config, cleanup = self._init_dirs()

        try:
            v = vyper.Vyper()
            v.set_config_name(config)
            v.set_config_type("toml")
            v.set_default("key", "default")

            entries = os.listdir(root)
            for entry in entries:
                if os.path.isdir(entry):
                    v.add_config_path(entry)

            v.read_in_config()

            self.assertEqual("value is " + v._config_paths[0].name, v.get_string("key"))
        finally:
            cleanup()

    def test_wrong_dirs_search_not_found(self) -> None:
        _, config, cleanup = self._init_dirs()

        try:
            v = vyper.Vyper()
            v.set_config_name(config)
            v.set_default("key", "default")

            v.add_config_path("whattayoutalkingabout")
            v.add_config_path("thispathainthere")

            self.assertRaises(errors.ConfigFileNotFoundError, v.read_in_config)

            self.assertEqual("default", v.get_string("key"))
        finally:
            cleanup()

    def test_config_type_selects_matching_file(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "config.json"), "w", encoding="utf-8") as fp:
                fp.write('{"source": "json"}')
            with open(os.path.join(root, "config.yaml"), "w", encoding="utf-8") as fp:
                fp.write("source: yaml\n")

            self.v.add_config_path(root)
            self.v.set_config_type("yaml")
            self.v.read_in_config()

            self.assertEqual("yaml", self.v.get_string("source"))

    def test_default_extension_order_prefers_json(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "config.json"), "w", encoding="utf-8") as fp:
                fp.write('{"source": "json"}')
            with open(os.path.join(root, "config.yaml"), "w", encoding="utf-8") as fp:
                fp.write("source: yaml\n")

            self.v.add_config_path(root)
            self.v.read_in_config()

            self.assertEqual("json", self.v.get_string("source"))

    def test_yaml_and_yml_are_aliases_for_file_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, "config.yml"), "w", encoding="utf-8") as fp:
                fp.write("source: yml\n")

            self.v.add_config_path(root)
            self.v.set_config_type("yaml")
            self.v.read_in_config()

            self.assertEqual("yml", self.v.get_string("source"))

    def test_merge_in_config_missing_file_raises_config_file_not_found(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            self.v.add_config_path(root)

            with self.assertRaises(errors.ConfigFileNotFoundError):
                self.v.merge_in_config()

    def test_bound_case_sensitivity(self) -> None:
        self._init_yaml()
        self.assertEqual("brown", self.v.get("eyes"))

        self.v.bind_env("eYEs", "TURTLE_EYES")
        os.environ["TURTLE_EYES"] = "blue"

        self.assertEqual("blue", self.v.get("eyes"))

        arg_set = argparse.ArgumentParser()
        arg_set.add_argument("--eyeballs", default="green")
        args = arg_set.parse_known_args()

        self.v.bind_arg("eYEs", vars(args[0])["eyeballs"])
        self.assertEqual("green", self.v.get("eyes"))

    def test_complex_bound_case_sensitivity(self) -> None:
        self._init_json(fixture=json_camel_case_example)
        self.assertEqual(["plain", "glazed"], self.v.get("Icings.Regular.Types"))

        self.v.bind_env("IcIngs.ReGular.TyPes", "REGULAR_ICING")
        self.v.bind_env("IcIngs.Premium", "PREMIUM_ICING")
        os.environ["REGULAR_ICING"] = "chocolate"
        os.environ["PREMIUM_ICING"] = "Sold Out"

        self.assertEqual("chocolate", self.v.get("Icings.Regular.Types"))
        self.assertEqual("Sold Out", self.v.get("Icings.Premium"))
        self.assertEqual("chocolate", self.v.get("Icings.Regular")["Types"])

        icings = self.v.get("icings")
        self.assertEqual("Sold Out", icings["Premium"])
        self.assertEqual({"Types": "chocolate"}, icings["Regular"])

    def test_sub(self) -> None:
        self.v.set_config_type("yaml")
        self.v.read_config(yaml_example)

        subv = self.v.sub("clothing")
        assert subv is not None
        self.assertEqual(self.v.get("clothing.pants.size"), subv.get("pants.size"))

        subv = self.v.sub("clothing.pants")
        assert subv is not None
        self.assertEqual(self.v.get("clothing.pants.size"), subv.get("size"))

        subv = self.v.sub("clothing.pants.size")
        self.assertEqual(subv, None)

    def test_unmarshalling_with_aliases(self) -> None:
        self.v.set_default("Id", 1)
        self.v.set("name", "Steve")
        self.v.set("lastname", "Owen")

        self.v.register_alias("UserId", "Id")
        self.v.register_alias("Firstname", "name")
        self.v.register_alias("Surname", "lastname")

        cls = type("MyClass", (), {})
        c = self.v.unmarshall(cls)

        self.assertEqual(c.id, 1)
        self.assertEqual(c.firstname, "Steve")
        self.assertEqual(c.surname, "Owen")

    def test_get_bool(self) -> None:
        self.v.set("mykey", "FALSE")
        self.assertEqual(self.v.get_bool("mykey"), False)

        self.v.set("mykey", "fAlSe")
        self.assertEqual(self.v.get_bool("mykey"), False)

        # make sure we don't try to .lower() non-strings
        self.v.set("myintkey", 3)
        self.assertEqual(self.v.get_bool("myintkey"), True)

        self.v.set("myfloatkey", 3.14159)
        self.assertEqual(self.v.get_bool("myfloatkey"), True)

    def test_get_bytes(self) -> None:
        self.v.set("string", "value")
        self.v.set("integer", 42)

        self.assertEqual(b"value", self.v.get_bytes("string"))
        self.assertEqual(b"42", self.v.get_bytes("integer"))
        self.assertEqual(b"", self.v.get_bytes("missing"))

    def test_bind_env_without_key(self) -> None:
        self.assertEqual("bind_env missing key to bind to", self.v.bind_env())

    def test_config_type_case_insensitive(self) -> None:
        self.v.set_config_type("YAML")
        self.v.read_config(yaml_example)
        self.assertEqual(("steve", 35), (self.v.get("name"), self.v.get("age")))

    def test_merge_config(self) -> None:
        x = "a: abc"
        y = "b: xyz"
        self.v.set_config_type("yaml")

        self.v.read_config(x)
        self.assertEqual(self.v.get("a"), "abc")

        self.v.merge_config(y)
        self.assertEqual(self.v.get("a"), "abc")
        self.assertEqual(self.v.get("b"), "xyz")

    def test_merge_overwrite_key(self) -> None:
        x = "a: abc"
        y = "a: xyz"
        self.v.set_config_type("yaml")

        self.v.read_config(x)
        self.assertEqual(self.v.get("a"), "abc")

        self.v.merge_config(y)
        self.assertEqual(self.v.get("a"), "xyz")

    def test_merge_recurse_missing_source_key(self) -> None:
        x = "a: abc"
        y = """a: xyz
b:
  c: def"""
        self.v.set_config_type("yaml")

        self.v.read_config(x)
        self.assertEqual(self.v.get("a"), "abc")

        self.v.merge_config(y)
        self.assertEqual(self.v.get("a"), "xyz")
        self.assertEqual(self.v.get("b.c"), "def")

    def test_merge_recurse_missing_destination_key(self) -> None:
        x = """a: abc
b:
  c: xyz"""
        y = "a: xyz"
        self.v.set_config_type("yaml")

        self.v.read_config(x)
        self.assertEqual(self.v.get("a"), "abc")

        self.v.merge_config(y)
        self.assertEqual(self.v.get("a"), "xyz")
        self.assertEqual(self.v.get("b.c"), "xyz")

    def test_not_found(self) -> None:
        not_found_key = "not.found.key"
        self.assertEqual(self.v.get(not_found_key), None)
        self.assertEqual(self.v.get_string(not_found_key), "")
        self.assertEqual(self.v.get_int(not_found_key), 0)
        self.assertEqual(self.v.get_float(not_found_key), 0.0)
        self.assertEqual(self.v.get_bool(not_found_key), False)
        self.assertEqual(self.v.get_bytes(not_found_key), b"")

    def test_nested_keys_with_environment_variables(self) -> None:
        os.environ["ENV_PREFIX_NAME"] = "john"
        os.environ["ENV_PREFIX_CLOTHING_PANTS_SIZE"] = "small"

        self._init_yaml()
        self.v.set_env_prefix("env_prefix")
        self.v.automatic_env()

        self.assertEqual("small", self.v.get("clothing.pants.size"))
        self.assertEqual(35, self.v.get("age"))
        self.assertEqual("john", self.v.get("name"))

    def test_nested_defaults_same_as_config(self) -> None:
        self._init_json()
        self.v.set_default(
            "ingredients",
            {
                "batter": {
                    "Regular": {
                        "milk": "raw",
                    }
                }
            },
        )

        self.v.debug()

        self.assertEqual("raw", self.v.get("ingredients.batter.Regular.milk"))

    def test_read_in_config_uses_utf8(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            config_path = os.path.join(root, "config.yaml")
            with open(config_path, "w", encoding="utf-8") as fp:
                fp.write("name: café\n")

            self.v.set_config_file(config_path)
            self.v.read_in_config()

            self.assertEqual("café", self.v.get_string("name"))

    def test_read_in_config_preserves_config_on_parse_error(self) -> None:
        self.v.set_config_type("yaml")
        self.v.read_config("name: steve")

        with tempfile.TemporaryDirectory() as root:
            config_path = os.path.join(root, "config.yaml")
            with open(config_path, "w", encoding="utf-8") as fp:
                fp.write("name: [unterminated\n")

            self.v.set_config_file(config_path)

            with self.assertRaises(util.ConfigParserError):
                self.v.read_in_config()

        self.assertEqual("steve", self.v.get_string("name"))
