from pathlib import Path

SHA = "ea13857b70b74175dc6cbc6ac03c2c70fc49ef26f0ac58fc5d9d977d014acf86"


def test_cxdec_tools_is_bundled_with_its_license_and_provenance():
    tool_dir = Path(__file__).resolve().parents[2] / "tools"  # the repo's tools/, not a test fixture's
    assert (tool_dir / "Cxdec_Tools" / "cxdec-tools.exe").is_file()
    assert "MIT License" in (tool_dir / "Cxdec_Tools" / "LICENSE-Cxdec_Tools.txt").read_text(encoding="utf-8")
    readme = (tool_dir / "README.md").read_text(encoding="utf-8")
    assert SHA in readme.lower() and "c25804340610" in readme and "rustc 1.97.1" in readme
