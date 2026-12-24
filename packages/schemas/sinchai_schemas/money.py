"""Rupees the way they are written in India: 1,28,104 and not 128,104."""


def inr(x: float) -> str:
    n = str(abs(round(x)))
    head, tail = n[:-3], n[-3:]
    while len(head) > 2:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"{'-' if round(x) < 0 else ''}₹{head + ',' if head else ''}{tail}"
