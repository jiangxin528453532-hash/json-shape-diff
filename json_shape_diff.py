#!/usr/bin/env python3
"""Compare local JSON documents without exposing their values."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import sys

VERSION = "0.1.0"
KINDS = ("missing", "extra", "type", "value")


class InputError(Exception):
    """A deliberately value-free input error."""


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InputError("duplicate object key")
        result[key] = value
    return result


def constant(_):
    raise InputError("non-finite JSON number")


def load_json(path: Path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            return json.load(stream, object_pairs_hook=pairs,
                             parse_float=Decimal, parse_int=Decimal,
                             parse_constant=constant)
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON at line {exc.lineno}, column {exc.colno}") from None
    except (OSError, UnicodeError):
        raise InputError("could not read UTF-8 JSON") from None
    except (RecursionError, InvalidOperation, ValueError):
        raise InputError("unsupported JSON depth or number") from None


def pointer(parts):
    return "".join("/" + part.replace("~", "~0").replace("/", "~1") for part in parts)


def parse_pointer(value):
    if value == "":
        return ()
    if not value.startswith("/"):
        raise InputError("ignore path must be an RFC 6901 JSON pointer")
    parts = []
    for part in value[1:].split("/"):
        out = []
        i = 0
        while i < len(part):
            if part[i] == "~":
                if i + 1 >= len(part) or part[i + 1] not in "01":
                    raise InputError("invalid escape in ignore path")
                out.append("~" if part[i + 1] == "0" else "/")
                i += 2
            else:
                out.append(part[i])
                i += 1
        parts.append("".join(out))
    return tuple(parts)


def kind(value):
    # bool is a subclass of int, but JSON booleans and numbers are distinct.
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, Decimal):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def compare(expected, actual, ignored=(), shape_only=False):
    """Return (path, category) pairs without returning input values.

    Missing/extra subtrees are reported once, by their highest missing key.
    Array elements are aligned by index, never by inferred IDs or fuzzy match.
    """
    skips = set(ignored)
    changes = []

    def record(path, category):
        if path not in skips:
            changes.append((path, category))

    def walk(left, right, path=()):
        if path in skips:
            return
        left_kind, right_kind = kind(left), kind(right)
        if left_kind != right_kind:
            record(path, "type")
        elif left_kind == "object":
            for key in sorted(left.keys() | right.keys()):
                subpath = path + (key,)
                if key not in right:
                    record(subpath, "missing")
                elif key not in left:
                    record(subpath, "extra")
                else:
                    walk(left[key], right[key], subpath)
        elif left_kind == "array":
            for index in range(max(len(left), len(right))):
                subpath = path + (str(index),)
                if index >= len(right):
                    record(subpath, "missing")
                elif index >= len(left):
                    record(subpath, "extra")
                else:
                    walk(left[index], right[index], subpath)
        elif not shape_only and left != right:
            record(path, "value")

    walk(expected, actual)
    return changes


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compare JSON structure and values locally without printing values.")
    parser.add_argument("expected", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--shape-only", action="store_true",
                        help="ignore differences between primitive values of the same JSON type")
    parser.add_argument("--ignore", action="append", default=[], metavar="POINTER",
                        help="skip an exact JSON Pointer path and its subtree; repeatable")
    parser.add_argument("--show-paths", action="store_true",
                        help="include changed JSON pointers (key names may be sensitive)")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        skipped = tuple(parse_pointer(path) for path in args.ignore)
        for role, filename in (("expected", args.expected), ("actual", args.actual)):
            try:
                data = load_json(filename)
            except InputError as exc:
                raise InputError(f"{role}: {exc}") from None
            if role == "expected":
                expected = data
            else:
                actual = data
        changes = compare(expected, actual, skipped, args.shape_only)
    except RecursionError:
        print("json-shape-diff: nesting exceeds supported depth", file=sys.stderr)
        return 2
    except InputError as exc:
        print(f"json-shape-diff: {exc}", file=sys.stderr)
        return 2
    counts = Counter(category for _, category in changes)
    result = {"match": not changes,
              "counts": {category: counts[category] for category in KINDS}}
    if args.show_paths:
        result["changes"] = [{"path": pointer(path), "kind": category}
                             for path, category in changes]
    print(json.dumps(result, indent=2, ensure_ascii=True))
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())
