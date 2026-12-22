"""Execution strategies and decoding of archived executor reports."""

EXECUTION_MODES = ("entry-exit", "all-boundaries", "calls", "assertions")


def vc_label(calls: bool, assertions: bool) -> str:
    """The label is derived for report readers. Only the flags configure execution."""
    if calls and assertions:
        return "all-boundaries"
    if calls:
        return "calls"
    return "assertions" if assertions else "entry-exit"


def boundary_flags(record):
    if "call_vc" in record or "assertion_vc" in record:
        flags = record["call_vc"], record["assertion_vc"]
        if any(type(v) is not bool for v in flags):
            raise ValueError("invalid boundary flags")
        return flags
    # Archived reports used a single switch.
    label = normalize_execution_mode(record.get("mode"))
    return label in ("calls", "all-boundaries"), label in (
        "assertions",
        "all-boundaries",
    )


EXECUTION_STRATEGIES = ("inline", "modular")
EXECUTION_SEMANTICS = {"inline": "inline-preserve/v1", "modular": "modular-symbolic/v1"}


def execution_semantics(strategy: str) -> str:
    return EXECUTION_SEMANTICS[strategy]


MODE_ALIASES = {"expand": "entry-exit", "no-expand": "all-boundaries"}


def normalize_execution_mode(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("invalid report VC label")
    value = MODE_ALIASES.get(value, value)
    if value not in EXECUTION_MODES:
        raise ValueError("invalid report VC label")
    return value


def normalize_execution_strategy(value: str) -> str:
    if not isinstance(value, str) or value not in EXECUTION_STRATEGIES:
        raise ValueError("execution strategy must be inline or modular")
    return value
