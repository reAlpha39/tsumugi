"""The edits to the game's own `system.lua` that make it draw English letters at half width.

The game gives every character a full-width cell. These edits halve ASCII in the message window and the backlog, wrap
by the new widths, and show `〓` as a heart. Each must fit exactly once, so an unknown version is refused, not broken.
"""

from __future__ import annotations

import re

from app.engines.nscripter2.game_files import MARKER

UNKNOWN = "this game's system.lua is a version Tsumugi does not know"

# The two known versions name the backlog's variables differently: (characters, position, flag).
_VERSIONS = (("code", "ptr", "putflag"), ("textcode", "textptr", "textputflag"))
_NL = "\r\n"
_HELPERS = _NL.join([
    "TSU_HALF={}",
    'for i,v in ipairs(encoding.utf8_to_utf16(" !\\"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\\\]^_`abcdefghijklmnopqrstuvwxyz{|}~")) do TSU_HALF[v]=true end',
    # Only a font with square letters is halved: the save screen's is narrow already.
    "function TSU_IS(c,fp) return TSU_HALF[c] and fp.width*4>fp.height*3 end",
    "function TSU_PX(c,px,fp) if TSU_IS(c,fp) then return px/2 end return px end",
    "function TSU_FONT(fp) local t={} for k,v in pairs(fp) do t[k]=v end t.width=fp.width/2 return font.create(t) end",
    ""])
# "\227\128\128" is the full-width space that keeps English narration from being read as a command.
_MESSAGE = _NL.join([
    '\tif stext and stext:sub(1,3)=="\\227\\128\\128" and (stext:byte(4) or 255)<128 then stext=stext:sub(4) end',
    '\tif stext then stext=stext:gsub("〓","❤") end',
    ""])
_BACKLOG = _NL.join([
    "\t\tTSU_F2=TSU_FONT(opt.fp)",
    "\t\tif not {put} then",
    "\t\t\tlocal tw,th=target:getsize()",
    "\t\t\tif opt.h>1 and opt.y+(opt.h-1)*opt.py+opt.fh+2>th then opt.py=math.floor((th-opt.y-opt.fh-2)/(opt.h-1)) end",
    "\t\tend",
    ""])
# Each edit: what it looks for, and what stands there afterwards (m: the match, v: the version's names).
_EDITS = (
    (r"^(local DIVISION=32)", lambda m, v: _HELPERS + m[1]),
    (r"^\tlocal logtbl=", lambda m, v: _MESSAGE + m[0]),
    (r"^\t\tlocal fnt=font\.create\(opt\.fp\)\r\n", lambda m, v: f"{m[0]}\t\tlocal fnthalf=TSU_FONT(opt.fp){_NL}"),
    (r"FONT_PUT_CODE\(tex,fnt,v,textx,opt\.y,opt\)\r\n(\t+)textx=textx\+opt\.px",
     lambda m, v: f"FONT_PUT_CODE(tex,TSU_IS(v,opt.fp) and fnthalf or fnt,v,textx,opt.y,opt){_NL}"
                  f"{m[1]}textx=textx+TSU_PX(v,opt.px,opt.fp)"),
    (r"^\t\ttextf=font\.create\(opt\.fp\)\r\n", lambda m, v: m[0] + _BACKLOG.replace("{put}", v[2])),
    (r"FONT_PUT_CODE\((target|texttarget),textf,c,textx,texty,(opt|textopt)\)",
     lambda m, v: f"FONT_PUT_CODE({m[1]},TSU_IS(c,{m[2]}.fp) and TSU_F2 or textf,c,textx,texty,{m[2]})"),
    (r"textx=textx\+(opt|textopt)\.px(\r\n\t+local kinsokunum=0)",
     lambda m, v: f"textx=textx+TSU_PX(c,{m[1]}.px,{m[1]}.fp){m[2]}"),
    (r"(\t+)if textx\+kinsokunum\*(opt|textopt)\.px>=",
     lambda m, v: f"{m[1]}local kinsokuw=0{_NL}"
                  f"{m[1]}for k=0,kinsokunum-1 do kinsokuw=kinsokuw+TSU_PX({v[0]}[{v[1]}+k],"
                  f"{m[2]}.px,{m[2]}.fp) end{_NL}"
                  f"{m[1]}if textx+kinsokuw>="),
)


def patch(data: bytes) -> bytes:
    """`system.lua` with the edits, marked as ours. Raises `RuntimeError` for a version they do not fit."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise RuntimeError(UNKNOWN) from None
    names = next((v for v in _VERSIONS if f"{v[0]}[{v[1]}+kinsokunum]" in text), None)
    if names is None:
        raise RuntimeError(UNKNOWN)
    for pattern, edit in _EDITS:
        text, found = re.subn(pattern, lambda match: edit(match, names), text, flags=re.M)
        if found != 1:
            raise RuntimeError(UNKNOWN)
    return f"{MARKER}{_NL}{text}".encode("utf-8")
