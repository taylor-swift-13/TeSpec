"""Audit a narrow, optional repair pass over Fulminate's generated C.

Keep the original file and verdict. The second arm only names existing ghost
values, gives invalid tag spellings fresh identifiers, and groups a generated
comma expression. Never infer a witness or delete an ownership or value check.
Spans in the returned log are offsets in the *unmodified* translation unit.
"""

import re

_NAME = r"[A-Za-z_]\w*"
_TRIVIA = re.compile(
    r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|^[ \t]*\#[^\n]*""",
    re.MULTILINE,
)


def _mask(text):
    return _TRIVIA.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), text)


def _balanced(code, start, opening, closing):
    depth = 0
    for i in range(start, len(code)):
        if code[i] == opening:
            depth += 1
        elif code[i] == closing:
            depth -= 1
            if not depth:
                return i
    return None


def _tags(code, text):
    """Rename each malformed enum member and exactly its tag-position uses."""
    enums = list(re.finditer(r"\benum CN_GHOST_ENUM\s*\{([^{};]*)\}\s*;", code))
    if len(enums) != 1:
        return
    enum = enums[0]
    names = [s.strip() for s in enum[1].split(",")]
    if len(names) != len(set(names)) or not all(
        re.fullmatch(r"[A-Z][A-Z_0-9]*(?: +[A-Z][A-Z_0-9]*)*", n) for n in names
    ):
        return
    for ordinal, name in enumerate(names):
        if " " not in name:
            continue
        fresh = f"CN_GHOST_REPAIRED_TAG_{ordinal}"
        if re.search(rf"\b{fresh}\b", text):
            continue
        spots = list(re.finditer(rf"\b{re.escape(name)}\b", code))
        if sum(enum.start(1) <= m.start() < enum.end(1) for m in spots) != 1:
            continue
        if not all(
            (enum.start(1) <= m.start() < enum.end(1))
            or (
                re.search(
                    r"(?:\benum CN_GHOST_ENUM ghost_spec = |\bpush_ghost_frame\()$",
                    code[: m.start()],
                )
                and code[m.end() :].startswith((",", ";"))
            )
            for m in spots
        ):
            continue
        for m in spots:
            yield "ghost_tag", m.span(), fresh, enum.start()


def _forwarding(code, text):
    """An unbound ghost actual can refer to a precondition's suffixed local."""
    binds = re.compile(
        rf"\b(?P<type>cn_\w+)\* (?P<name>{_NAME})_cn"
        r"(?: = (?:\((?P=type)\*\) load_arg_from_ghost_frame\(\d+\)|map_create\(\));"
        r"|;\s*(?P=name)_cn = [^;{}]+;)"
    )
    actual = re.compile(
        rf"\badd_arg_to_ghost_frame\(\d+, (?P<map>\(cn_\w+\*\) cn_map_get_\w+\()?(?P<value>{_NAME})(?(map),|\);)"
    )
    for start in re.finditer(r"^\s*\{", code, re.MULTILINE):
        if not re.match(
            r"\s*(?:\w+[ *]+)*__cn_ret;\s*cn_bump_frame_id\b", code[start.end() :]
        ):
            continue
        end = _balanced(code, start.end() - 1, "{", "}")
        if end is None:
            continue
        params = re.search(r"\(([^(){};]*)\)\s*$", code[: start.end() - 1])
        prefix = text[start.end() : end]
        marker = prefix.find("/* C OWNERSHIP */")
        if (
            not params
            or marker < 0
            or not prefix.lstrip().startswith("/* EXECUTABLE CN PRECONDITION */")
        ):
            continue
        body = code[start.end() : end]
        args = {a.start("value") for a in actual.finditer(body)}
        if not args:
            continue
        for load in binds.finditer(body, 0, min(marker, min(args))):
            name = load["name"]
            if re.search(rf"\b{name}\b", params[1]) or re.search(
                rf"(?m)^\s*#\s*define\s+{name}\b", text
            ):
                continue
            if body[: load.start()].count("{") != body[: load.start()].count("}"):
                continue
            if len(re.findall(rf"\b\w+\* {name}_cn\b", body)) != 1:
                continue
            # Structure fields use their own namespace. Skip any other
            # raw spelling outside ghost-argument slots, including a local.
            refs = [
                r
                for r in re.finditer(rf"\b{name}\b", body)
                if not re.search(
                    r"(?:\.|->|\bcn_member_shift\([^;()]*,\s*)$", body[: r.start()]
                )
            ]
            if not all(r.start() in args for r in refs):
                continue
            for ref in refs:
                yield (
                    "ghost_actual",
                    (start.end() + ref.start(), start.end() + ref.end()),
                    name + "_cn",
                    start.end() + load.start(),
                )


def _loops(code, text):
    """Preserve C99 for scope and left-to-right evaluation of registration."""
    init = re.compile(
        rf"\bfor\s*\(\s*(?P<type>{_NAME}(?: {_NAME})*) (?P<name>{_NAME}) = "
        r"(?P<expr>c_add_to_ghost_state\(\(&(?P=name)\), sizeof\((?P=type)\), "
        r"get_cn_stack_depth\(\)\), -?\d+);"
    )
    for m in init.finditer(code):
        end = _balanced(code, code.index("(", m.start()), "(", ")")
        if end is None:
            continue
        addr = m["name"] + "_addr_cn"
        # A declared pointer or other use would make the intended binding unclear.
        if re.search(rf"\*\s*{addr}\b", code) or re.search(
            rf"(?m)^\s*#\s*define\s+{addr}\b", text
        ):
            continue
        # A nested invariant may also read the outer induction variable.
        block = re.compile(r"\s*\{").match(code, end + 1)
        if block:
            stop = _balanced(code, block.end() - 1, "{", "}")
            if stop is None or any(
                inner["name"] == m["name"]
                for inner in init.finditer(code, block.end(), stop)
            ):
                continue
            end = stop
        refs = list(re.compile(rf"\b{addr}\b").finditer(code, m.end(), end))
        if not all(
            re.search(r"\bowned_\w+\($", code[: r.start()])
            and code[r.end() :].startswith(", LOOP,")
            for r in refs
        ):
            continue
        yield "for_initializer", m.span("expr"), f"({m['expr']})", m.start()
        for ref in refs:
            yield (
                "for_address",
                ref.span(),
                f"convert_to_cn_pointer((&{m['name']}))",
                m.start(),
            )


def repair(text):
    """Return generated C and a deterministic, replayable list of edits."""
    if not text.startswith("#define __CN_INSTRUMENT\n"):
        return text, []
    code = _mask(text)
    changes = []
    for rule in (_tags, _forwarding, _loops):
        for kind, (lo, hi), after, origin in rule(code, text):
            if code[lo:hi] != text[lo:hi]:
                continue
            changes.append(
                {
                    "kind": kind,
                    "start": lo,
                    "end": hi,
                    "line": text.count("\n", 0, lo) + 1,
                    "before": text[lo:hi],
                    "after": after,
                    "evidence": text.count("\n", 0, origin) + 1,
                }
            )
    changes.sort(key=lambda e: e["start"])
    result = text
    last = len(text)
    for e in reversed(changes):
        if e["end"] > last:
            raise ValueError("overlapping generated C repairs")
        result = result[: e["start"]] + e["after"] + result[e["end"] :]
        last = e["start"]
    return result, changes
