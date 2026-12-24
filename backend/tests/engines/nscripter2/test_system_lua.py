"""The edits that make the game's own `system.lua` draw English."""

from __future__ import annotations

import pytest

from app.engines.nscripter2.game_files import MARKER
from app.engines.nscripter2.system_lua import UNKNOWN, patch
from tests.engines.nscripter2.helpers import OLD_SYSTEM, SYSTEM


@pytest.mark.parametrize(("data", "code", "put", "target", "opt"), [
    (SYSTEM, "code[ptr+k]", "putflag", "target", "opt"),
    (OLD_SYSTEM, "textcode[textptr+k]", "textputflag", "texttarget", "textopt"),
])
def test_the_edits_fit_both_versions(data, code, put, target, opt):
    before, after = data.decode().split("\r\n"), patch(data).decode().split("\r\n")
    assert after[0] == MARKER
    assert [line for line in before if line not in after] == [
        "\t\t\tFONT_PUT_CODE(tex,fnt,v,textx,opt.y,opt)",
        "\t\t\ttextx=textx+opt.px",
        f"\t\t\t\tFONT_PUT_CODE({target},textf,c,textx,texty,{opt})",
        f"\t\t\t\ttextx=textx+{opt}.px",
        f"\t\t\t\tif textx+kinsokunum*{opt}.px>={opt}.x+{opt}.w*{opt}.px then",
    ]
    for line in (
        "\t\tlocal fnthalf=TSU_FONT(opt.fp)",
        "\t\t\tFONT_PUT_CODE(tex,TSU_IS(v,opt.fp) and fnthalf or fnt,v,textx,opt.y,opt)",
        "\t\t\ttextx=textx+TSU_PX(v,opt.px,opt.fp)",
        "\t\tTSU_F2=TSU_FONT(opt.fp)",
        f"\t\tif not {put} then",
        f"\t\t\t\tFONT_PUT_CODE({target},TSU_IS(c,{opt}.fp) and TSU_F2 or textf,c,textx,texty,{opt})",
        f"\t\t\t\ttextx=textx+TSU_PX(c,{opt}.px,{opt}.fp)",
        f"\t\t\t\tfor k=0,kinsokunum-1 do kinsokuw=kinsokuw+TSU_PX({code},{opt}.px,{opt}.fp) end",
        f"\t\t\t\tif textx+kinsokuw>={opt}.x+{opt}.w*{opt}.px then",
    ):
        assert after.count(line) == 1, line


@pytest.mark.parametrize("cut", range(11))
@pytest.mark.parametrize("data", [SYSTEM, OLD_SYSTEM])
def test_a_missing_line_is_refused(data, cut):
    lines = data.split(b"\r\n")
    del lines[cut]
    with pytest.raises(RuntimeError, match=UNKNOWN):
        patch(b"\r\n".join(lines))


@pytest.mark.parametrize("data", [SYSTEM + SYSTEM, SYSTEM + OLD_SYSTEM, b"\xff\xfe", b""])
def test_anything_else_is_refused(data):
    with pytest.raises(RuntimeError, match=UNKNOWN):
        patch(data)
