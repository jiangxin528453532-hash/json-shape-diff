# JSON Shape Diff

An offline, privacy-conscious CLI for checking exported JSON before and after
a change. Compare structures, strict JSON types and primitive values without
printing the values themselves. Useful for export compatibility and regression
checks. Uses only Python 3.10+ standard library.

## Quick start

```sh
python3 json_shape_diff.py examples/expected.json examples/actual.json --ignore /exported_at
```

Example output (exit 1):

```json
{
  "match": false,
  "counts": {
    "missing": 0,
    "extra": 1,
    "type": 1,
    "value": 1
  }
}
```

- `--shape-only` checks keys, array length/index alignment and JSON types
  without checking same-type primitive values.
- `--ignore /some/key` skips the exact RFC 6901 JSON pointer and its subtree.
  Repeat the flag for multiple paths. Use `~0` for a literal tilde and `~1`
  for a literal slash; `--ignore ''` skips the entire document.
- `--show-paths` also prints changed paths and categories, never values.
  **Paths can expose object key names**; review output before sharing.
- Exit 0: comparison matches, 1: differences, 2: invalid input/arguments.

`missing` and `extra` count the highest unmatched key or array index once;
`type` counts type mismatches; `value` counts different same-type primitive
values. Objects are order independent; arrays compare by index, so reordering
can cause multiple findings. JSON numbers compare as exact decimals
(e.g. 1 equals 1.0; booleans remain distinct from numbers).

## Input and limits

UTF-8 JSON (with optional BOM), rejecting duplicate object keys and
nonstandard non-finite numbers. The tool loads both documents in memory and
traverses their nested structures; very large or deeply nested files may
exceed practical memory/recursion limits. It is not a JSON Schema validator
and does not match array records by identity, compute patch files, infer
semantics, or guarantee that paths/counts are nonsensitive.

No network, no input writes, no telemetry. By default, the output contains
only aggregate counts; avoid including real exports in public repositories.
Use a trusted local invocation and synthetic examples in bug reports.

## 中文说明

本地离线 JSON 导出结构对比工具，可在升级或修改接口后检查导出字段是否遗漏、
增加、类型变更或值变化。只需 Python 3.10+ 标准库。

```sh
python3 json_shape_diff.py examples/expected.json examples/actual.json --ignore /exported_at
```

默认只输出四类变更的数量，不展示原值或字段名。使用 `--shape-only`
仅检查结构和类型；使用 `--show-paths` 显示差异路径（键名可能包含敏感信息，
分享前人工检查）。`--ignore` 接受 RFC 6901 JSON Pointer，可重复指定；
仅忽略精确路径及其子树。数组按下标比较，不识别业务主键。数字按精确十进制
比较，布尔值与数字类型不同。输入限定合法 UTF-8 JSON，不允许重复键及 NaN、
Infinity。大型及超深嵌套文件可能超出内存限制，不是 JSON Schema 校验器。

退出码：0 匹配，1 差异，2 输入或参数错误。不联网、不改动输入文件、无遥测。

## Test

```sh
python3 -m unittest discover -s tests -v
```

All fixtures are fictional. MIT License.
