import json

import pytest
from conftest import ROOT

from desmos_music.build import build_state
from desmos_music.pretty import latex_to_text


@pytest.mark.parametrize("latex,text", [
    ("h\\left(x\\right)=\\operatorname{mod}\\left(\\frac{x}{2},1\\right)", "h(x) = mod(x/2, 1)"),
    ("v_{kick}\\left(x\\right)=\\left\\{h\\left(x\\right)<0.3:1.5e^{-14h\\left(x\\right)}-2.1\\right\\}",
     "v_kick(x) = {h(x) < 0.3: 1.5e^(-14h(x)) - 2.1}"),
    ("v_{bend}\\left(x\\right)=-1+\\frac{3w\\left(x\\right)^{2}}{12}", "v_bend(x) = -1 + 3w(x)^2/12"),
    ("v_{a}\\left(x\\right)=\\left\\{16\\le x<64:-\\frac{17}{12}\\right\\}", "v_a(x) = {16 ≤ x < 64: -17/12}"),
    ("P_{a}=\\left[0,\\frac{0}{0},3\\right]", "P_a = [0, 0/0, 3]"),
    ("\\operatorname{tone}\\left(B\\cdot2^{F\\left(t\\right)}\\cdot K,G\\left(t\\right)\\right)",
     "tone(B·2^F(t)·K, G(t))"),
    ("y=\\frac{a+b}{c}", "y = (a + b)/c"),
    ("y=\\frac{0.35}{12}\\sin\\left(6\\pi x\\right)", "y = 0.35/12·sin(6πx)"),
    ("y=\\frac{a}{2}x", "y = a/2·x"),
    ("y=\\frac{\\operatorname{mod}\\left(x,16\\right)}{8}", "y = mod(x, 16)/8"),
])
def test_latex_to_text(latex, text):
    assert latex_to_text(latex) == text


def test_every_bundled_line_converts():
    for f in sorted((ROOT / "songs").glob("*.json")):
        for e in build_state(json.loads(f.read_text()))["expressions"]["list"]:
            if "latex" in e:
                text = latex_to_text(e["latex"])
                assert "\\" not in text and "{" not in text.replace("{", "", text.count("}")), (f.name, text)
