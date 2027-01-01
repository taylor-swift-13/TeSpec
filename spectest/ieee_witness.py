"""Propose exact finite Flocq values from captured IEEE storage words."""


def finite_term(width, word):
    """Round-trip these fields in Rocq before using a cell in a proof."""
    precision, limit = {32: (24, 128), 64: (53, 1024)}[width]
    sign, magnitude = divmod(word, 1 << (width - 1))
    prefix = f"{precision} {limit} {'true' if sign else 'false'}"
    if not magnitude:
        return f"(@Binary.B754_zero {prefix})"
    exponent, mantissa = divmod(magnitude, 1 << (precision - 1))
    if exponent == 2 * limit - 1:
        return None
    # Subnormals share the minimum normal exponent, without the hidden bit.
    if exponent:
        mantissa += 1 << (precision - 1)
    scale = max(exponent, 1) - limit - precision + 2
    return f"(@Binary.B754_finite {prefix} (Z.to_pos {mantissa}) ({scale}) eq_refl)"


def observed(heap, name, element):
    """Only direct, ordered, fully initialized observations are candidates."""
    addresses = heap.sources.get(name, ())
    values = heap.bindings[name]
    if not addresses or len(addresses) != len(values):
        return None
    width = int(element[2:])
    ty = {32: "float", 64: "double"}[width]
    acc = f"(@nil {element})"
    for address, value in zip(reversed(addresses), reversed(values)):
        kind, token = heap.cells[address]
        if kind != ty or token is None or type(value) is not float:
            return None
        term = finite_term(width, int(token.split(":")[1], 16))
        if term is None or heap.read(address) != value:
            return None
        acc = f"(@cons {element} {term} {acc})"
    if len(acc) > 16384:
        return None
    return {"type": f"list {element}", "rocq": acc}
