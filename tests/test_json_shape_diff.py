import contextlib
from decimal import Decimal
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from json_shape_diff import compare, parse_pointer, pointer, load_json, InputError

SCRIPT = Path(__file__).resolve().parents[1] / "json_shape_diff.py"


class CompareTests(unittest.TestCase):
    def test_object_order(self):
        self.assertEqual(compare({"a": True, "b": None}, {"b": None, "a": True}), [])

    def test_json_types_strict(self):
        self.assertEqual(compare(True, Decimal(1)), [((), "type")])
        self.assertEqual(compare(None, ""), [((), "type")])
        self.assertEqual(compare(Decimal(1), "1"), [((), "type")])

    def test_numeric_precision(self):
        self.assertEqual(compare(Decimal("1.0"), Decimal(1)), [])
        self.assertEqual(compare(Decimal("1.0000000000000000000001"), Decimal(1)),
                         [((), "value")])

    def test_nested_and_arrays(self):
        left = {"k": [True, False, {"a": None}], "m": {"nested": True}}
        right = {"k": [False, True, {"b": None}], "n": []}
        self.assertEqual(compare(left, right), [
            (("k", "0"), "value"), (("k", "1"), "value"),
            (("k", "2", "a"), "missing"), (("k", "2", "b"), "extra"),
            (("m",), "missing"), (("n",), "extra")])
        self.assertEqual(compare([True], [True, None]), [(("1",), "extra")])

    def test_shape_only(self):
        self.assertEqual(compare({"x": "yes", "y": [False, None]},
                                 {"x": "no", "y": [True, ""]}, shape_only=True),
                         [(("y", "1"), "type")])

    def test_escaped_pointers(self):
        parts = ("a/b", "~x", "")
        self.assertEqual(pointer(parts), "/a~1b/~0x/")
        self.assertEqual(parse_pointer(pointer(parts)), parts)
        self.assertEqual(parse_pointer(""), ())
        for invalid in ["a", "/~", "/~2"]:
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                parse_pointer(invalid)

    def test_ignore_subtree_and_absent_paths(self):
        self.assertEqual(compare({"a": {"x": True}, "b": None}, {"b": None},
                                 ignored=[("a",)]), [])
        self.assertEqual(compare({"a": {"x": True}}, {"a": {"x": False}},
                                 ignored=[("a",)]), [])
        self.assertEqual(compare([], {"a": 1}, ignored=[()]), [])
        self.assertEqual(compare({"a/b": True}, {"a/b": False},
                                 ignored=[parse_pointer("/a~1b")]), [])
        self.assertEqual(compare({"a": True}, {"a": False}, ignored=[("absent",)]),
                         [(("a",), "value")])


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.left = self.root / "left.json"
        self.right = self.root / "right.json"

    def tearDown(self):
        self.temp.cleanup()

    def run_cli(self, left, right, *options):
        self.left.write_text(left, encoding="utf-8")
        self.right.write_text(right, encoding="utf-8")
        return subprocess.run([sys.executable, str(SCRIPT), str(self.left),
                               str(self.right), *options], capture_output=True, text=True)

    def test_cli_default_never_shows_keys_or_values(self):
        run = self.run_cli('{"synthetic-key":"example-before"}',
                           '{"synthetic-key":"example-after"}')
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("synthetic-key", run.stdout + run.stderr)
        self.assertNotIn("example-before", run.stdout + run.stderr)
        self.assertNotIn("example-after", run.stdout + run.stderr)
        self.assertEqual(json.loads(run.stdout)["counts"]["value"], 1)

    def test_cli_paths_only(self):
        run = self.run_cli('{"a/b":"example-before"}', '{"a/b":null}', "--show-paths")
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stdout)["changes"],
                         [{"path": "/a~1b", "kind": "type"}])
        self.assertNotIn("example-before", run.stdout)

    def test_cli_equal_ignoring_exact_pointer(self):
        run = self.run_cli('{"a":1,"b":1.00}', '{"a":2,"b":1}', "--ignore", "/a")
        self.assertEqual(run.returncode, 0)
        self.assertTrue(json.loads(run.stdout)["match"])

    def test_cli_invalid_inputs_hide_raw_content(self):
        for raw in ['{"synthetic-key":', '{"synthetic-key":1,"synthetic-key":2}',
                    '{"synthetic-key":NaN}', 'Infinity']:
            with self.subTest(raw=raw):
                run = self.run_cli(raw, '{}')
                self.assertEqual(run.returncode, 2)
                self.assertNotIn("synthetic-key", run.stdout + run.stderr)
                self.assertEqual(run.stdout, "")

    def test_cli_invalid_pointer(self):
        run = self.run_cli("{}", "{}", "--ignore", "synthetic-key")
        self.assertEqual(run.returncode, 2)
        self.assertNotIn("synthetic-key", run.stderr)

    def test_cli_utf8_bom(self):
        run = self.run_cli('\ufeff{"文字":true}', '{"文字":false}', "--shape-only")
        self.assertEqual(run.returncode, 0)

    def test_invalid_encoding_and_missing_file(self):
        self.left.write_bytes(b'\xff')
        with self.assertRaisesRegex(InputError, "could not read UTF-8 JSON"):
            load_json(self.left)
        with self.assertRaisesRegex(InputError, "could not read UTF-8 JSON"):
            load_json(self.right)


if __name__ == "__main__":
    unittest.main()
