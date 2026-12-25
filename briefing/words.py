"""Numbers in words. Merlin's voice is British, so there is an "and" after the hundreds."""
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
BIG = ((10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand"))


def two(n: int) -> str:
    return ONES[n] if n < 20 else TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")


def whole(n: int) -> str:
    """1986: one thousand nine hundred and eighty-six."""
    if n < 100:
        return two(n)
    if n < 1000:
        return f"{ONES[n // 100]} hundred" + (f" and {two(n % 100)}" if n % 100 else "")
    for size, word in BIG:
        if n >= size:
            rest = n % size
            return f"{whole(n // size)} {word}" + ("" if not rest else f" and {two(rest)}" if rest < 100 else f" {whole(rest)}")
    return str(n)


def figure(x: float, places: int = 0) -> str:
    """12.8: twelve point eight. 2,350,000: two point three five million. `places`: how many decimals were written, so that 3.0 can stay "three"."""
    for size, word in BIG[:3]:
        if x >= size and round(x / size, 2) * size == round(x, 6):
            return f"{figure(round(x / size, 2))} {word}"
    head, _, tail = f"{x:.10f}".rstrip("0").partition(".")
    return whole(int(head)) + (" point " + " ".join(ONES[int(c)] for c in tail) if tail else "")
