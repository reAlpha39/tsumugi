import gzip
import hashlib
import re
from pathlib import Path

SHA = "ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86"


def test_cxdec_tools_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"  # the repo's tools/, not a test fixture's
    assert (tool_dir / "Cxdec_Tools" / "cxdec-tools.exe").is_file()
    assert "MIT License" in (tool_dir / "Cxdec_Tools" / "LICENSE-Cxdec_Tools.txt").read_text(encoding="utf-8")
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert SHA in readme.lower() and "c25804340610" in readme and "rustc 1.97.1" in readme


def _listed(readme: str, folder: str) -> dict[str, str]:
    """The `<sha256>  tools/<folder>/<file>` lines of tools/README.md, by file."""
    return {m[2]: m[1] for m in re.finditer(rf"^([0-9a-f]{{64}})  tools/{folder}/(.+)$", readme, re.MULTILINE)}


def _on_disk(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in folder.rglob("*") if p.is_file()}


GARBRO_LIBRARIES = (
    "BCnEncoder", "CommunityToolkit.HighPerformance", "Concentus", "Concentus.Oggfile", "SharpZipLib",
    "K4os.Compression.LZ4", "NAudio", "Newtonsoft.Json", "NVorbis", "SixLabors.ImageSharp", "Snappier", "SQLite", "libwebp",
    "ZstdSharp", "Microsoft.Bcl.HashCode", "System.Memory",
)


def test_garbro_console_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    files = _on_disk(tool_dir / "GARbro")
    assert _listed(readme, "GARbro") == files
    assert {"GARbro.Console.exe", "ArcFormats.dll", "GameData/Formats.dat"} <= files.keys()
    # Microsoft's cabinet package names no license, so its two DLLs stay out
    assert not [name for name in files if "cab" in name.lower()]
    # without it .NET refuses the format DLLs of a browser-downloaded zip, and every archive is "unknown format"
    assert '<loadFromRemoteSources enabled="true"/>' in (tool_dir / "GARbro" / "GARbro.Console.exe.config").read_text(encoding="utf-8")
    assert "MIT License" in (tool_dir / "GARbro" / "LICENSE-GARbro.txt").read_text(encoding="utf-8")
    assert "009c09de1ba67754d9aa8a580a7b2e21a1831cd6" in readme and "1.0.2.3" in readme


def test_garbro_names_the_license_of_every_library():
    folder = Path(__file__).resolve().parents[2] / "tools" / "GARbro"
    text = (folder / "LICENSES-libraries.txt").read_text(encoding="utf-8")
    listed = text.split("=" * 100)[0]
    for name in GARBRO_LIBRARIES:
        assert name in listed, name
    dlls = [p.name for p in folder.rglob("*.dll")]
    ours = ("ArcFormats.dll", "ArcExtra.dll", "ArcLegacy.dll", "GameRes.dll", "Net20.dll")  # GARbro's own, MIT
    assert not [name for name in dlls if name not in ours and name not in listed]


def test_msg_tool_is_our_build_with_its_licenses_and_source():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    files = _on_disk(tool_dir / "msg-tool")
    assert _listed(readme, "msg-tool") == files
    assert {"msg_tool.exe", "COPYING", "LICENSES.txt", "CHANGES-TSUMUGI.md", "names.txt.gz"} == files.keys()
    exe = (tool_dir / "msg-tool" / "msg_tool.exe").read_bytes()
    assert exe[:2] == b"MZ" and b"steamless" not in exe.lower()  # its license does not go with the GPL
    assert "GNU GENERAL PUBLIC LICENSE\n                       Version 3" in (tool_dir / "msg-tool" / "COPYING").read_text(encoding="utf-8")
    # GPL-3.0 asks for the source of the build we ship
    assert "https://github.com/reAlpha39/msg-tool/releases/tag/v0.4.0-alpha.3-tsumugi.1" in readme
    assert "msg-tool-v0.4.0-alpha.3-tsumugi.1-source.tar.gz" in readme
    # one part comes from a repository without a license: said, not hidden
    for name in ("LICENSES.txt", "CHANGES-TSUMUGI.md"):
        assert "cxdec-hxv4-static-analysis" in (tool_dir / "msg-tool" / name).read_text(encoding="utf-8"), name


def test_the_names_list_is_bundled_and_names_a_hashed_file(tmp_path):
    from app import msg_tool
    from app.core.config import Settings
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    packed = (tool_dir / msg_tool.NAMES).read_bytes()
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert _listed(readme, "msg-tool")["names.txt.gz"] == hashlib.sha256(packed).hexdigest()
    names = gzip.decompress(packed).decode("utf-8").split("\n")
    assert names == sorted(set(names)) and len(names) == 194_913
    assert not [name for name in names if re.search(r'[\\/:*?"<>|\0]', name) or name[-1] in " ."]  # each is a file name
    name = next(n for n in names if n.endswith(".ks.scn"))
    (tmp_path / msg_tool.hashed_name(name)).write_bytes(b"x")
    assert msg_tool.name_hashed_files(Settings(tool_dir=tool_dir), tmp_path) == 1 and (tmp_path / name).is_file()


def test_xp3_brute_is_the_shareable_build_with_its_licenses():
    """An exe built from upstream may not be passed on (GPL-2.0 Unicorn beside Apache-2.0-only code): only our fork's may."""
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    for name in ("xp3brute.exe", "COPYING", "LICENSES.txt", "THIRD_PARTY_NOTICES.md"):
        path = tool_dir / "xp3-brute" / name
        assert path.is_file(), name
        assert f"{hashlib.sha256(path.read_bytes()).hexdigest()}  tools/xp3-brute/{name}" in readme, name
    assert "Version 2, June 1991" in (tool_dir / "xp3-brute" / "COPYING").read_text(encoding="utf-8")
    exe = (tool_dir / "xp3-brute" / "xp3brute.exe").read_bytes()
    assert not [word for word in (b"codespan", b"spirv", b"pure-magic", b"fs-walk", b"retrowin32") if word in exe]


def test_the_windows_bundle_pins_the_backend_requirements():
    root = Path(__file__).resolve().parents[2]
    bundled = (root / "packaging" / "requirements-windows.txt").read_text(encoding="utf-8")
    for pin in (root / "backend" / "requirements.txt").read_text(encoding="utf-8").split():
        assert f"{pin} --hash=sha256:" in bundled, pin


def test_krkrpatch_is_bundled_with_its_license_source_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    sizes = {"KrkrPatchLoader.exe": 224_768, "KrkrPatch.dll": 391_680}
    for name in ("KrkrPatchLoader.exe", "KrkrPatch.dll", "LICENSE-KrkrPatch.txt", "KrkrPatch-1.2-source.zip"):
        path = tool_dir / "KrkrPatch" / name
        assert path.is_file(), name
        assert f"{hashlib.sha256(path.read_bytes()).hexdigest()}  tools/KrkrPatch/{name}" in readme, name
        if name in sizes:
            assert path.stat().st_size == sizes[name], name
    assert "GNU GENERAL PUBLIC LICENSE" in (tool_dir / "KrkrPatch" / "LICENSE-KrkrPatch.txt").read_text(encoding="utf-8")
    assert "crskycode/KrkrPatch" in readme and "v1.2" in readme
