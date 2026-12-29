"""One ranked value for fixed bindings, finite terms and Rocq applications.

The declaration supplies the rank even for []. Children have independent
lengths. Addresses stay ordinary Z leaves, never inferred from list order.
"""

from dataclasses import dataclass


def rank_of(ty):
    ty = "".join(ty.split())
    rank = 0
    while ty.startswith("list(") and ty.endswith(")"):
        rank += 1
        ty = ty[5:-1]
    return rank if ty == "Z" and rank <= 16 else None


@dataclass(frozen=True, slots=True)
class Value:
    rank: int
    data: int | tuple

    @classmethod
    def read(cls, rank, raw):
        if rank is None or not 0 <= rank <= 16:
            raise ValueError("unsupported sequence rank")
        if rank == 0:
            if type(raw) is not int:
                raise ValueError("expected integer leaf")
            return cls(rank, raw)
        if not isinstance(raw, list) or len(raw) > 128:
            raise ValueError("expected bounded sequence")
        return cls(rank, tuple(cls.read(rank - 1, x) for x in raw))

    def unpack(self):
        return [x.unpack() for x in self.data] if self.rank else self.data

    def rocq(self):
        if not self.rank:
            return str(self.data) if self.data >= 0 else f"({self.data})"
        if not self.data:
            ty = "Z"
            for _ in range(self.rank - 1):
                ty = f"list ({ty})"
            return f"(@nil ({ty}))"
        return "[" + "; ".join(x.rocq() for x in self.data) + "]"


def environment(contract, point):
    env = {}
    for ds, field in ((contract["args"], "args"), (contract["with"], "values")):
        values = point["bind"][field]
        for decl in ds:
            name, symbol = decl["name"], decl["symbol"]
            if symbol in env:
                raise ValueError("ambiguous fixed value")
            if name in values:
                env[symbol] = Value.read(rank_of(decl["type"]), values[name])
    return env
