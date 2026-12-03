"""Desmos LaTeX -> plain text you can read in a terminal.

    \\frac{3w\\left(x\\right)^{2}}{12}  ->  3w(x)^2/12
    \\left\\{h<0.3:1.5e^{-14h}\\right\\}  ->  {h < 0.3: 1.5e^(-14h)}

It covers the LaTeX this package writes (and what people type in Desmos),
not LaTeX in general.
"""

from __future__ import annotations

WORDS = {
    "\\cdot": "·", "\\le": " ≤ ", "\\ge": " ≥ ", "\\pi": "π", "\\to": " → ",
    "\\left(": "(", "\\right)": ")", "\\left[": "[", "\\right]": "]",
    "\\left\\{": "{", "\\right\\}": "}", "\\left|": "|", "\\right|": "|",
    "\\sin": "sin", "\\cos": "cos", "\\min": "min", "\\max": "max", "\\ln": "ln",
    "\\{": "{", "\\}": "}", "\\ ": " ",
}


def _group(s: str, i: int) -> tuple[str, int]:
    """The {...} group (or single character) starting at s[i] -> (inside, next index)."""
    if i < len(s) and s[i] == "{":
        depth = 0
        for j in range(i, len(s)):
            depth += {"{": 1, "}": -1}.get(s[j], 0)
            if depth == 0:
                return s[i + 1:j], j + 1
        raise ValueError(f"unbalanced braces in {s!r}")
    return s[i:i + 1], i + 1


def _wrap(text: str) -> str:
    """Parenthesise a sum or difference, so a/b stays unambiguous. Binary + and -
    are written with spaces around them, so a single term has no spaces."""
    depth = 0
    for i, ch in enumerate(text):
        depth += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(ch, 0)
        if depth == 0 and text.startswith((" + ", " - "), i):
            return f"({text})"
    return text


def latex_to_text(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        if s.startswith("\\frac", i):
            num, i = _group(s, i + 5)
            den, i = _group(s, i)
            out.append(f"{_wrap(latex_to_text(num))}/{_wrap(latex_to_text(den))}")
            if i < len(s) and (s[i].isalpha() or s[i] == "\\" and not s.startswith(("\\right", "\\le", "\\ge", "\\cdot"), i)):
                out.append("·")  # 0.35/12·sin(6πx), not 0.35/12sin(6πx)
            continue
        if s.startswith("\\operatorname", i):
            name, i = _group(s, i + 13)
            out.append(name)
            continue
        if s[i] in "^_":
            mark = s[i]
            body, i = _group(s, i + 1)
            text = latex_to_text(body)
            if mark == "_" or " " not in text and "-" not in text:
                out.append(f"{mark}{text}")
            else:
                out.append(f"^({text})")
            continue
        word = next((w for w in sorted(WORDS, key=len, reverse=True) if s.startswith(w, i)), None)
        if word:
            out.append(WORDS[word])
            i += len(word)
            continue
        ch = s[i]
        if ch == " ":  # plain spaces mean nothing in LaTeX
            i += 1
            continue
        if ch in "<>":
            out.append(f" {ch} ")
        elif ch in ":=":
            out.append(f"{ch} " if ch == ":" else " = ")
        elif ch == "," and out and out[-1] != " ":
            out.append(", ")
        elif ch in "+" or (ch == "-" and out and out[-1] not in ("(", "[", "{", " = ", ", ", ": ", "^")):
            out.append(f" {ch} ")
        else:
            out.append(ch)
        i += 1
    text = "".join(out)
    while "  " in text:
        text = text.replace("  ", " ")
    return text.replace("( ", "(").replace(" )", ")").strip()
