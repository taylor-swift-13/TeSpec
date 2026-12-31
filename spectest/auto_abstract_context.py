"""Kernel proofs that hold for every interpretation of an Extern signature.

The printed goals can mention a mathematical function declared only in C.
Keep the printer's definitions byte-for-byte and discharge the function as
a Section variable before auditing the proofs. No interpretation is chosen.
"""

import json
import re
from hashlib import sha256
from pathlib import Path

from . import goal_module
from .auto_definitions import frozen_bytes, require
from .core import JobError, qcp_annotations

_NAME = r"[A-Za-z_][A-Za-z0-9_]*"
_DECL = re.compile(rf"\s*\(\s*({_NAME})\s*:\s*([^()]+)\)")
_TYPES = {
    "Z": "Coq.Numbers.BinNums.Z",
    "bool": "Coq.Init.Datatypes.bool",
    "nat": "Coq.Init.Datatypes.nat",
    "list Z": "(Coq.Init.Datatypes.list Coq.Numbers.BinNums.Z)",
}


def _signatures(source):
    """Parse complete first-order declaration blocks. Never interpolate a type."""
    signatures = {}
    for token in qcp_annotations(source, include_line=True):
        body = token[0][3:-2] if token[0].startswith("/*@") else token[0][3:]
        if not re.match(r"\s*Extern\b", body):
            continue
        tail = re.sub(r"^\s*Extern\b(?:\s+Coq\b)?", "", body).rstrip()
        while tail:
            decl = _DECL.match(tail)
            require(decl, "unsupported_extern_declaration")
            name = decl[1]
            require(name != "_" and name not in signatures and "_wit_" not in name,
                    "ambiguous_extern_name")
            parts = [" ".join(t.split()) for t in decl[2].split("->")]
            require(len(parts) > 1 and all(t in _TYPES for t in parts[:-1])
                    and parts[-1] in (*_TYPES, "Prop"), "unsupported_extern_type")
            signatures[name] = " -> ".join(_TYPES.get(t, "Prop") for t in parts)
            tail = tail[decl.end():]
    return signatures


def prepare(case, raw, roots):
    """Reconstruct the universally quantified context from the frozen input."""
    manifest = case["vc"]
    require(not case.get("auto_guard_recheck")
            and not any(manifest.get(key) for key in (
                "coq_dependencies", "runtime_dependencies", "generated_coq_dependencies",
                "opaque_imports"))
            and manifest["source"] == case["generated_source"]
            and manifest["source"] == json.loads(Path(manifest["manifest"]).read_bytes())["source"]
            and sha256(raw).hexdigest() == manifest["immutable_sha256"]["goal"],
            "unverified_extern_context")
    digest = case["generated_source_sha256"]
    source = frozen_bytes(manifest["source"], digest).decode()
    require("#" not in source, "preprocessed_extern_context")
    signatures = _signatures(source)
    # A Section cannot contain a Module Type. Validate the complete inert
    # interface against its declaration spine, then omit just that interface.
    header = goal_module._HEADER_BYTES.match(raw)
    module = Path(manifest["files"]["goal"]).stem
    require(header and header[0].count(b"Require Import") == 1
            and goal_module.eligible(raw, module, roots), "unsupported_extern_interface")
    end = raw.index(b"Module Type VC_Correct.\n")
    body = raw[header.end():end]
    for sentence in body.rstrip().removesuffix(b".").split(b".\n\n"):
        decl = goal_module._START.match(sentence)
        require(decl and (goal_module._plain_body(sentence[decl.end():])
                          or goal_module._LINK.fullmatch(sentence[decl.end():])),
                "unsupported_extern_definition")
    text = body.decode()
    names = set(re.findall(_NAME, text))
    signatures = {k: v for k, v in signatures.items() if k in names}
    bound = set(re.findall(rf"\b({_NAME})\s*:", text))
    require(signatures and not bound.intersection(signatures), "shadowed_extern")
    # Check absence in the actual printer namespace before adding any names.
    section = (
        "".join(f"Fail Check @{name}.\n" for name in signatures)
        + "Module TeSpecAutoDecide.\nSection TeSpecAbstract.\n"
        + "".join(f"Variable {name} : {ty}.\n" for name, ty in signatures.items())
    )
    prefix = header[0] + section.encode() + body
    return prefix, {
        "generated_source_sha256": digest,
        "prefix_sha256": sha256(prefix).hexdigest(),
        "signatures": signatures,
    }


_TACTICS = r"""
Ltac parametric :=
  first [assumption | reflexivity |
    lazymatch goal with
    | H : _ /\ _ |- _ => destruct H; parametric
    | H : _ \/ _ |- _ => destruct H; parametric
    | |- _ \/ _ => first [solve [left; parametric] | right; parametric]
    | |- _ /\ _ => split; parametric
    | |- forall _, _ => intros; parametric
    | _ => first [congruence | lia | exfalso; congruence]
    end].
Ltac abstract_goal :=
  cbv beta iota zeta delta
    [naive_C_Rules.derivable1 naive_C_Rules.andp naive_C_Rules.orp
     naive_C_Rules.truep naive_C_Rules.coq_prop naive_C_Rules.impp];
  parametric.
"""


def retry(case, raw, roots, error, *, batch):
    from .auto_decide import _audited_program, _batch_program

    message = error.stderr
    if isinstance(message, bytes):
        message = message.decode(errors="replace")
    missing = re.search(rf"Error: The reference ({_NAME}) was not found in the current environment\.",
                        message or "")
    if not missing:
        return None
    try:
        prefix, context = prepare(case, raw, roots)
    except (JobError, KeyError, OSError, TypeError, ValueError):
        # Preserve the original compiler diagnostic outside this fragment.
        return None
    if missing[1] not in context["signatures"]:
        return None
    lemmas = [
        f"Lemma checked_{i} : {root}.\nProof. unfold {root}. timeout 1 abstract_goal. Qed.\n"
        for i, root in enumerate(roots)
    ]
    lemmas.append("End TeSpecAbstract.\n")
    program = _audited_program(_TACTICS, lemmas, len(roots))
    return prefix, _batch_program(program, roots) if batch else program, context
