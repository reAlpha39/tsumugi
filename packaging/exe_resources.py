"""What Windows shows and applies for our two programs: python3 exe_resources.py <icon.ico> <version> <result.res>.

It writes the icon, the name and version, and the manifest as a .res file, which Rust's linker takes as it is, so the
build needs no Windows tool.
"""
import re
import struct
import sys
from pathlib import Path

ICON, GROUP, VERSION, MANIFEST = 3, 14, 16, 24  # RT_ICON, RT_GROUP_ICON, RT_VERSION, RT_MANIFEST
US_ENGLISH, UTF_16 = 0x0409, 1200

# What python.exe has too: file paths over 260 characters, and message boxes in the current Windows style.
MANIFEST_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
  <trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
    <requestedExecutionLevel level="asInvoker" uiAccess="false"/>
  </requestedPrivileges></security></trustInfo>
  <compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
    <supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/>
  </application></compatibility>
  <application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
    <longPathAware xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">true</longPathAware>
  </windowsSettings></application>
  <dependency><dependentAssembly>
    <assemblyIdentity type="win32" name="Microsoft.Windows.Common-Controls" version="6.0.0.0"
                      processorArchitecture="*" publicKeyToken="6595b64144ccf1df" language="*"/>
  </dependentAssembly></dependency>
</assembly>
"""


def _padded(data: bytes) -> bytes:
    return data + bytes(-len(data) % 4)


def _entry(kind: int, number: int, data: bytes) -> bytes:
    """One resource of a .res file: its sizes, type and number, then memory flags and language."""
    return _padded(struct.pack("<II4HIHHII", len(data), 32, 0xFFFF, kind, 0xFFFF, number, 0, 0,
                               US_ENGLISH if kind else 0, 0, 0) + data)


def _node(key: str, value: bytes | str = b"", children: tuple[bytes, ...] = ()) -> bytes:
    """One block of a version resource; the length of a text counts characters, not bytes."""
    text = isinstance(value, str)
    raw = f"{value}\0".encode("utf-16-le") if text else value
    body = _padded(bytes(6) + f"{key}\0".encode("utf-16-le")) + raw
    for child in children:
        body = _padded(body) + child
    return struct.pack("<3H", len(body), len(raw) // 2 if text else len(raw), text) + body[6:]


def _version_info(version: str) -> bytes:
    text = version.removeprefix("v")
    major, minor, patch, build = ([int(n) for n in re.findall(r"\d+", text.split("-")[0])] + [0] * 4)[:4]
    numbers = (major << 16 | minor, patch << 16 | build)
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, *numbers, *numbers, 0x3F, 0, 0x40004, 1, 0, 0, 0)  # an NT program
    texts = {"FileDescription": "Tsumugi", "ProductName": "Tsumugi", "FileVersion": text, "ProductVersion": text}
    table = _node(f"{US_ENGLISH:04x}{UTF_16:04x}", children=tuple(_node(k, v) for k, v in texts.items()))
    translation = _node("Translation", struct.pack("<HH", US_ENGLISH, UTF_16))
    return _node("VS_VERSION_INFO", fixed,
                 (_node("StringFileInfo", children=(table,)), _node("VarFileInfo", children=(translation,))))


def res_file(ico: bytes, version: str) -> bytes:
    count = struct.unpack_from("<H", ico, 4)[0]
    pictures, group = [], struct.pack("<HHH", 0, 1, count)
    for number in range(1, count + 1):
        about, size, at = struct.unpack_from("<8sII", ico, 6 + 16 * (number - 1))
        pictures.append(_entry(ICON, number, ico[at:at + size]))
        group += about + struct.pack("<IH", size, number)
    return b"".join([_entry(0, 0, b""), *pictures, _entry(GROUP, 1, group), _entry(VERSION, 1, _version_info(version)),
                     _entry(MANIFEST, 1, MANIFEST_XML.encode())])


if __name__ == "__main__":
    icon, version, result = sys.argv[1:]
    Path(result).write_bytes(res_file(Path(icon).read_bytes(), version))
