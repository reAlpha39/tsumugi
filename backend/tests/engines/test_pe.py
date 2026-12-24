from app.engines.pe import embedded_images, read_resource

_RSRC_RVA = 0x1000
_HEADERS = 0x200


def _directory(entries: list[tuple[int, int]], named: int) -> bytes:
    head = bytearray(16)
    head[12:14] = named.to_bytes(2, "little")
    head[14:16] = (len(entries) - named).to_bytes(2, "little")
    return bytes(head) + b"".join(n.to_bytes(4, "little") + o.to_bytes(4, "little") for n, o in entries)


def _build_rsrc(resources: dict[tuple[str, str], bytes]) -> bytes:
    """A `.rsrc` tree of type -> name -> language 1041 -> data. Offsets are from the section start."""
    types: dict[str, list[tuple[str, bytes]]] = {}
    for (type_name, name), data in resources.items():
        types.setdefault(type_name, []).append((name, data))
    out = bytearray(16 + 8 * len(types))

    def append(blob: bytes) -> int:
        at = len(out)
        out.extend(blob)
        return at

    def string(text: str) -> int:
        return 0x80000000 | append(len(text).to_bytes(2, "little") + text.encode("utf-16-le"))

    root = []
    for type_name, items in types.items():
        names = []
        for name, data in items:
            data_at = append(data)
            data_entry = append((_RSRC_RVA + data_at).to_bytes(4, "little") + len(data).to_bytes(4, "little") + bytes(8))
            language = append(_directory([(1041, data_entry)], 0))
            names.append((string(name), 0x80000000 | language))
        type_dir = append(_directory(names, len(names)))
        root.append((string(type_name), 0x80000000 | type_dir))
    out[:16 + 8 * len(root)] = _directory(root, len(root))
    return bytes(out)


def make_pe(resources: dict[tuple[str, str], bytes]) -> bytes:
    """The smallest PE32 the reader accepts, with one `.rsrc` section."""
    rsrc = _build_rsrc(resources)
    head = bytearray(_HEADERS)
    head[0:2] = b"MZ"
    head[0x3C:0x40] = (0x80).to_bytes(4, "little")
    head[0x80:0x84] = b"PE\x00\x00"
    head[0x86:0x88] = (1).to_bytes(2, "little")  # NumberOfSections
    head[0x94:0x96] = (224).to_bytes(2, "little")  # SizeOfOptionalHeader
    opt = 0x98
    head[opt:opt + 2] = (0x10B).to_bytes(2, "little")
    head[opt + 92:opt + 96] = (16).to_bytes(4, "little")  # NumberOfRvaAndSizes
    head[opt + 112:opt + 116] = _RSRC_RVA.to_bytes(4, "little")
    section = opt + 224
    head[section:section + 8] = b".rsrc\x00\x00\x00"
    for at, value in ((8, len(rsrc)), (12, _RSRC_RVA), (16, len(rsrc)), (20, _HEADERS)):
        head[section + at:section + at + 4] = value.to_bytes(4, "little")
    return bytes(head) + rsrc


def test_a_named_resource_is_read():
    exe = make_pe({("KEY_CODE", "KEY"): b"abc", ("V_CODE2", "DATA"): b"defgh"})
    assert read_resource(exe, "V_CODE2", "DATA") == b"defgh"
    assert read_resource(exe, "V_CODE2") == b"defgh"  # no name: the type's first one
    assert read_resource(exe, "v_code2", "data") == b"defgh"
    assert read_resource(exe, "V_CODE2", "KEY") is None
    assert read_resource(exe, "MISSING") is None


def test_bytes_that_are_not_an_exe_have_no_resource():
    assert read_resource(b"MZ" + bytes(100), "KEY_CODE") is None
    assert read_resource(make_pe({("KEY_CODE", "KEY"): b"abc"})[:300], "KEY_CODE") is None


def test_an_exe_inside_an_exe_is_found_after_the_outer_one():
    inner = make_pe({("KEY_CODE", "KEY"): b"abc"})
    outer = make_pe({("ICON", "A"): b"x"}) + b"MZ not an exe" + bytes(64) + inner
    images = list(embedded_images(outer))
    assert images[0] == outer and images[1] == inner and len(images) == 2
