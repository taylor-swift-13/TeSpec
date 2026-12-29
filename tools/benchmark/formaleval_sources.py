"""Index FormalEval HumanEval declarations without compiling or running C.

A row identifies a task, its statement prefix, its QCP target, and zero or
more CN targets. The primary CN file and any declared alternatives stay
separate. Hashes cover original UTF-8 bytes except for body_sha256 and
helpers_sha256. These hash compact, ASCII-escaped JSON lists of body tokens
and of [signature, body tokens] for local helpers in source order. A signature
joins tokens with one space. Lexical matches establish neither contract
equivalence nor program equivalence.

Offsets count Unicode characters in the unmodified file, starting at zero.
End offsets are exclusive. The spec includes its comment delimiters and the
body includes both braces. Preprocessor directives outside definitions, type
declarations, imports and external functions are outside the token comparison.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parents[4] / "FormalEval"
TASK = re.compile(r"p([0-9]{3})_([A-Za-z_]\w*)", re.ASCII)
MANIFEST = Path("c_verifier_references/cn/manifest.json")

# Maximal munch is essential. Deleting whitespace and comments in a string
# would conflate e.g. a + +b with a++ b, and can corrupt quoted literals.
TOKEN = re.compile(
    r"""(?P<directive>^[ \t]*\#[^\n]*)
    |(?P<skip>[^\S\n]+|\n|//[^\n]*)
    |(?P<comment>/\*[\s\S]*?\*/)
    |(?:u8|[LuU])?(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    |[A-Za-z_]\w*
    |(?:[0-9]|\.[0-9])(?:[eEpP][+-]|[\w.])*
    |>>=|<<=|\.\.\.|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&^|]=
    |/(?!\*)|[][(){}.,;:?~!%&*+=<>^|-]
    """,
    re.ASCII | re.VERBOSE | re.MULTILINE,
)


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _tokens(text):
    if re.search(r"\\\r?\n", text):
        raise ValueError("line splicing unsupported")
    pos = 0
    while pos < len(text):
        t = TOKEN.match(text, pos)
        if not t:
            raise ValueError(f"unsupported C token at offset {pos}")
        pos = t.end()
        if t.lastgroup != "skip":
            yield t


def read_problem(path: Path) -> str:
    """Return only the text before the reference section, preserving newlines."""
    lines = []
    with path.open("rb") as f:
        for line in f:
            if line.strip() == b"## Reference Implementation":
                return b"".join(lines).decode("utf-8")
            lines.append(line)
    raise ValueError(f"missing reference boundary in {path}")


def _definitions(text):
    """Split top-level function definitions in the corpus's C fragment."""
    depth = 0
    body_start = None
    head, annotations, body = [], [], []
    for t in _tokens(text):
        if t.lastgroup == "directive":
            if depth:
                raise ValueError("preprocessor directive inside definition")
            continue
        if t.lastgroup == "comment":
            if not depth and t[0].startswith("/*@"):
                annotations.append(t)
            continue
        token = t[0]
        if depth or token == "{":
            if not depth:
                body_start = t.start()
            body.append(token)
            depth += int(token == "{") - int(token == "}")
            if depth:
                continue
            if head and head[-1][0] == ")":
                # Plain named functions with non-nested argument declarators.
                names = [m[0] for m in head]
                if (
                    names.count("(") != 1
                    or names.count(")") != 1
                    or names.index("(") < 2
                ):
                    raise ValueError(f"unsupported declarator {names}")
                name = names[names.index("(") - 1]
                specs = [m for m in annotations if m.start() >= head[-1].end()]
                yield name, head, specs, body, body_start, t.end()
            head, annotations, body = [], [], []
        elif token == "}":
            raise ValueError("unmatched closing brace")
        elif token == ";":
            head, annotations = [], []
        else:
            head.append(t)
    if depth:
        raise ValueError("unclosed definition")


def _source(root, path, task, qcp=None):
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    candidates = {task, TASK.fullmatch(task)[2]}
    targets, helpers = [], []
    for name, head, specs, body, body_start, end in _definitions(text):
        sig = " ".join(t[0] for t in head)
        if name not in candidates:
            helpers.append([sig, body])
            continue
        if len(specs) != 1:
            raise ValueError(f"expected one annotation on {name} in {path}")
        spec = specs[0]
        required = ("Require", "Ensure") if qcp is None else ("ensures",)
        if not all(re.search(rf"\b{k}\b", spec[0]) for k in required):
            raise ValueError(f"incomplete target contract on {name} in {path}")
        start = head[0].start()
        targets.append(
            {
                "path": path.relative_to(root).as_posix(),
                "sha256": _sha(raw),
                "function": name,
                "signature": sig,
                "line": text.count("\n", 0, start) + 1,
                "start": start,
                "spec_start": spec.start(),
                "spec_end": spec.end(),
                "body_start": body_start,
                "body_end": end,
                "spec_sha256": _sha(spec[0].encode()),
                "body_sha256": _sha(json.dumps(body, separators=(",", ":")).encode()),
            }
        )
    if len(targets) != 1:
        raise ValueError(
            f"{path}: expected one target definition for {task}, got {len(targets)}"
        )
    [record] = targets
    record["helpers_sha256"] = _sha(json.dumps(helpers, separators=(",", ":")).encode())
    if qcp is not None:
        for label, field in (
            ("function", "function"),
            ("signature", "signature"),
            ("body", "body_sha256"),
            ("helpers", "helpers_sha256"),
        ):
            record["same_" + label] = qcp[field] == record[field]
    return record


def _distinct(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError(f"duplicate manifest field {name}")
        result[name] = value
    return result


def _cn_inventory(root, tasks):
    path = root / MANIFEST
    raw = path.read_bytes()
    manifest = json.loads(raw, object_pairs_hook=_distinct)
    if manifest["backend"] != "cn":
        raise ValueError(f"unexpected backend in {path}")
    records = {}
    for case in manifest["cases"]:
        task = case["task"]
        if task not in tasks or task in records:
            raise ValueError(f"unknown or duplicate CN task {task}")
        folder = path.parent / task
        files = case["files"]
        names = [task + ".c", *case.get("alternatives", [])]
        listed = {name for name in files if name.endswith(".c")}
        if set(names) != listed or len(names) != len(listed):
            raise ValueError(f"ambiguous CN variants for {task}")
        for name, digest in files.items():
            f = folder / name
            if (
                not f.resolve().is_relative_to(folder.resolve())
                or not folder.resolve().is_relative_to(root)
                or Path(name).as_posix() != name
                or ".." in Path(name).parts
                or Path(name).is_absolute()
            ):
                raise ValueError(f"invalid CN path {name}")
            if _sha(f.read_bytes()) != digest:
                raise ValueError(f"manifest digest mismatch for {task}/{name}")
        records[task] = [folder / name for name in names]
    return records, _sha(raw)


def build_index(root: Path = DEFAULT_ROOT) -> list[dict]:
    """Validate source inventories and return one row per QCP task."""
    root = root.resolve()
    files = {p.stem: p for p in (root / "input/humaneval").glob("*.c")}
    docs = {p.stem: p for p in (root / "raw/humaneval").glob("*.md")}
    if not files or files.keys() != docs.keys():
        raise ValueError(
            f"QCP/problem inventory mismatch: {files.keys() ^ docs.keys()}"
        )
    cn, digest = _cn_inventory(root, files)
    rows = []
    seen = set()
    for task in sorted(files):
        match = TASK.fullmatch(task)
        if not match or match[1] in seen:
            raise ValueError(f"invalid or duplicate task number: {task}")
        seen.add(match[1])
        problem = read_problem(docs[task])
        if re.findall(
            r"^## Problem \(HumanEval (\d+)\)\s*$", problem, re.MULTILINE
        ) != [str(int(match[1]))]:
            raise ValueError(f"problem number mismatch for {task}")
        qcp = _source(root, files[task], task)
        variants = [_source(root, f, task, qcp) for f in cn.get(task, ())]
        rows.append(
            {
                "task": task,
                "problem": {
                    "path": docs[task].relative_to(root).as_posix(),
                    "sha256": _sha(problem.encode()),
                },
                "qcp": qcp,
                "cn": variants[0] if variants else None,
                "alternatives": variants[1:],
                "manifest_sha256": digest,
            }
        )
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    args = parser.parse_args()
    print(
        json.dumps(build_index(args.root), ensure_ascii=False, indent=2, sort_keys=True)
    )


if __name__ == "__main__":
    main()
