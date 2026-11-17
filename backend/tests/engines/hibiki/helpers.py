"""Synthetic PE and archive builders for the hibiki tests.

Nothing here touches a real game: the PE is the smallest file our reader accepts,
with a `.text` XOR loop (optional) and a `.rsrc` tree holding `ARC/IDI_ARC`, and
the archives are built by `app.engines.hibiki.dat` itself so the tests exercise
the same encoder the product uses.
"""

from __future__ import annotations

from app.engines.hibiki.dat import DatEntry, build_dat, encode_toc, xor_payload

# A deterministic, non-repeating-looking 259-byte key, matching bride.exe's key length.
KEY = bytes((i * 37 + 11) & 0xFF for i in range(259))

_IMAGE_BASE = 0x400000
_TEXT_RVA = 0x1000
_RDATA_RVA = 0x2000
_RSRC_RVA = 0x3000
_FILE_ALIGN = 0x200
_SECTION_ALIGN = 0x1000
_HEADERS = 0x200


def build_idi_arc(init_text: bytes, lst_entries: list[DatEntry], key: bytes = KEY) -> bytes:
    """An `IDI_ARC` resource: an ordinary `.dat` holding `init.txt` and `system.lst`."""
    return build_dat([("init.txt", init_text), ("system.lst", encode_toc(lst_entries))], key)


def make_dat_with_lst(entries: list[tuple[str, bytes]], key: bytes = KEY) -> tuple[bytes, list[DatEntry]]:
    """A base `.dat` with a dummy (count 0) inline header, plus the `.lst` TOC describing its payloads."""
    body = bytearray(b"\x80\x80")  # count 0 -> the inline header lies; the `.lst` is the real TOC
    lst: list[DatEntry] = []
    for name, payload in entries:
        lst.append(DatEntry(name, 0xFFFF, len(payload), len(body)))
        body += xor_payload(payload, key)
    return bytes(body), lst


def _pad(data: bytes) -> bytes:
    rem = len(data) % _FILE_ALIGN
    return data if rem == 0 else data + bytes(_FILE_ALIGN - rem)


def _build_rsrc(idi_arc: bytes, rsrc_rva: int) -> bytes:
    """A minimal `ARC/IDI_ARC/1041` tree. Offsets follow the layout this function writes."""
    string_arc, string_idi = 88, 96
    data_entry = 72
    data_off = 112
    out = bytearray()

    def directory(named: int, ids: int) -> bytes:
        head = bytearray(16)
        head[12:14] = named.to_bytes(2, "little")
        head[14:16] = ids.to_bytes(2, "little")
        return bytes(head)

    def entry(name: int, offset: int) -> bytes:
        return name.to_bytes(4, "little") + offset.to_bytes(4, "little")

    # root -> type "ARC"
    out += directory(1, 0)
    out += entry(0x80000000 | string_arc, 0x80000000 | 24)
    # type "ARC" -> name "IDI_ARC"
    out += directory(1, 0)
    out += entry(0x80000000 | string_idi, 0x80000000 | 48)
    # name "IDI_ARC" -> language 1041 -> data entry
    out += directory(0, 1)
    out += entry(1041, data_entry)
    # data entry
    out += (rsrc_rva + data_off).to_bytes(4, "little")
    out += len(idi_arc).to_bytes(4, "little")
    out += bytes(8)
    # UTF-16 names
    out += (3).to_bytes(2, "little") + "ARC".encode("utf-16-le")
    out += (7).to_bytes(2, "little") + "IDI_ARC".encode("utf-16-le")
    out += idi_arc
    return bytes(out)


def build_pe(idi_arc: bytes, key: bytes = KEY, *, with_loop: bool = True, image_base: int = _IMAGE_BASE,
             text: bytes | None = None) -> bytes:
    """A tiny but structurally valid PE32: `.text`, `.rdata` (the key at its start) and `.rsrc`."""
    if text is None:
        if with_loop:
            # mov cl, [eax + key_va]; xor [edx+eax], cl; inc eax; cmp eax, key_len; jb
            text = (b"\x8a\x88" + (image_base + _RDATA_RVA).to_bytes(4, "little")
                    + b"\x30\x0c\x02\x40\x3d" + len(key).to_bytes(4, "little") + b"\x72\xe9")
        else:
            text = b"\x90" * 16
    rdata = _pad(key)
    rsrc = _pad(_build_rsrc(idi_arc, _RSRC_RVA))

    text_off = _HEADERS
    rdata_off = text_off + len(text)
    rsrc_off = rdata_off + len(rdata)

    opt = bytearray(224)
    opt[0:2] = (0x10B).to_bytes(2, "little")
    opt[2] = 14
    opt[4:8] = len(text).to_bytes(4, "little")  # SizeOfCode
    opt[8:12] = (len(rdata) + len(rsrc)).to_bytes(4, "little")  # SizeOfInitializedData
    opt[16:20] = _TEXT_RVA.to_bytes(4, "little")  # AddressOfEntryPoint
    opt[20:24] = _TEXT_RVA.to_bytes(4, "little")  # BaseOfCode
    opt[24:28] = _RDATA_RVA.to_bytes(4, "little")  # BaseOfData
    opt[28:32] = image_base.to_bytes(4, "little")
    opt[32:36] = _SECTION_ALIGN.to_bytes(4, "little")
    opt[36:40] = _FILE_ALIGN.to_bytes(4, "little")
    opt[40:42] = (6).to_bytes(2, "little")
    opt[48:50] = (6).to_bytes(2, "little")
    opt[56:60] = (0x4000).to_bytes(4, "little")  # SizeOfImage
    opt[60:64] = _HEADERS.to_bytes(4, "little")
    opt[68:70] = (2).to_bytes(2, "little")  # Subsystem GUI
    opt[92:96] = (16).to_bytes(4, "little")  # NumberOfRvaAndSizes
    opt[96 + 2 * 8:96 + 2 * 8 + 4] = _RSRC_RVA.to_bytes(4, "little")
    opt[96 + 2 * 8 + 4:96 + 2 * 8 + 8] = len(_build_rsrc(idi_arc, _RSRC_RVA)).to_bytes(4, "little")

    coff = bytearray(20)
    coff[0:2] = (0x14C).to_bytes(2, "little")
    coff[2:4] = (3).to_bytes(2, "little")
    coff[16:18] = (224).to_bytes(2, "little")
    coff[18:20] = (0x0102).to_bytes(2, "little")

    def section(name: bytes, vsize: int, vaddr: int, rsize: int, raw: int, characteristics: int) -> bytes:
        head = bytearray(40)
        head[0:8] = name.ljust(8, b"\x00")[:8]
        head[8:12] = vsize.to_bytes(4, "little")
        head[12:16] = vaddr.to_bytes(4, "little")
        head[16:20] = rsize.to_bytes(4, "little")
        head[20:24] = raw.to_bytes(4, "little")
        head[36:40] = characteristics.to_bytes(4, "little")
        return bytes(head)

    headers = bytearray(_HEADERS)
    headers[0:2] = b"MZ"
    headers[0x3C:0x40] = (0x80).to_bytes(4, "little")
    headers[0x80:0x84] = b"PE\x00\x00"
    headers[0x84:0x84 + 20] = coff
    headers[0x98:0x98 + 224] = opt
    sections = [
        section(b".text", len(text), _TEXT_RVA, len(text), text_off, 0x60000020),
        section(b".rdata", len(rdata), _RDATA_RVA, len(rdata), rdata_off, 0x40000040),
        section(b".rsrc", len(rsrc), _RSRC_RVA, len(rsrc), rsrc_off, 0x40000040),
    ]
    sh_at = 0x98 + 224
    for i, head in enumerate(sections):
        headers[sh_at + i * 40:sh_at + (i + 1) * 40] = head

    return bytes(headers) + text + rdata + rsrc


def variant_loop(key_va: int, key_len: int) -> bytes:
    """The same loop shape with a different byte register, `81 /7 imm32` and `0f 82 rel32`."""
    return (b"\x8a\x93" + key_va.to_bytes(4, "little")
            + b"\x30\x14\x11"
            + b"\x42"
            + b"\x81\xfa" + key_len.to_bytes(4, "little")
            + b"\x0f\x82" + bytes(4))
