import hashlib
from pathlib import Path

SHA = "ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86"


def test_cxdec_tools_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"  # the repo's tools/, not a test fixture's
    assert (tool_dir / "Cxdec_Tools" / "cxdec-tools.exe").is_file()
    assert "MIT License" in (tool_dir / "Cxdec_Tools" / "LICENSE-Cxdec_Tools.txt").read_text(encoding="utf-8")
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert SHA in readme.lower() and "c25804340610" in readme and "rustc 1.97.1" in readme


GARBRO_FILES = (
    "GARbro.Console.exe", "GARbro.Console.exe.config", "GameRes.dll", "GameRes.dll.config", "ArcFormats.dll",
    "ArcFormats.dll.config", "Net20.dll", "ICSharpCode.SharpZipLib.dll", "NAudio.dll", "NVorbis.dll",
    "System.Buffers.dll", "System.Memory.dll", "System.Runtime.CompilerServices.Unsafe.dll", "System.ValueTuple.dll",
    "GameData/Formats.dat",
)


def test_garbro_console_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    for name in GARBRO_FILES:
        path = tool_dir / "GARbro" / name
        assert path.is_file(), name
        assert f"{hashlib.sha256(path.read_bytes()).hexdigest()}  tools/GARbro/{name}" in readme, name
    assert "MIT License" in (tool_dir / "GARbro" / "LICENSE-GARbro.txt").read_text(encoding="utf-8")
    assert "b09ee4570ccb1daf6ac56710ee8934dc0b8baeb0" in readme and "TargetFrameworkVersion=v4.8" in readme


def test_xp3_brute_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    for name in ("xp3brute.exe", "LICENSE-xp3-brute.txt", "THIRD_PARTY_NOTICES.md",
                 "third_party/retrowin32/NOTICE.md", "third_party/retrowin32/LICENSE-APACHE-2.0.txt"):
        path = tool_dir / "xp3-brute" / name
        assert path.is_file(), name
        assert f"{hashlib.sha256(path.read_bytes()).hexdigest()}  tools/xp3-brute/{name}" in readme
    assert "MIT License" in (tool_dir / "xp3-brute" / "LICENSE-xp3-brute.txt").read_text(encoding="utf-8")
    assert "c82cb14302138125640478556723705aa720007b" in readme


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
