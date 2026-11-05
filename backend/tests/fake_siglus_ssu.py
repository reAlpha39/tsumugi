"""Fake `siglus-ssu` as a command line, driven by a JSON plan: the extraction's three calls and the build's five.

`FAKE_SIGLUS_PLAN` names the plan file, `FAKE_SIGLUS_LOG` the file each call's argv is appended to (one JSON line per
call), and `FAKE_SIGLUS_STAGES` the file that records what the stage held at an `--apply` or `-c` call. The plan's
keys are the ones `tests/engines/siglus/conftest.py` documents.

The shapes here are the ones measured on 0.5.8: the `test` report's `results[0]` fields, the `Output: ...` and
`Extracted scenes: N` lines of `-x`, one absolute `.dat.csv` path per text map from `-m`, a CSV written UTF-8 with a
BOM, the `key source` lines every call reading the key prints, the `counts:` block of `-a`, the `==== Compare ====`
report of `-a --payload`, the `textmap: applied N changes` / `textmap: <scene>.dat: no changes to apply` lines of
`-m --apply`, and its `map file not found` / `skip index N (text mismatch: ...)` refusals (exit 1).

`-c SRC OUT` without `--dat-repack` compiles the `.ss` files in SRC into an archive whose scene rows are
`[[0, 0, sha256 of the .ss bytes]]`, so a test can tell which source was compiled (the build's text routine fix).

An archive is a JSON file here: `{"counts": {...}, "scenes": {stem: rows}}` where a row is `[index, kind, text]`. That
is what `-c --dat-repack` writes, what `-a` reads, and what `-x` unpacks; a `source/` fixture writes the same shape as
the "original" archive. A `.pck` that is not JSON (part 1's placeholder bytes) gets the plan's own scene tree instead.
"""

import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

KEY = "00112233"
HEADER = ["index", "kind", "original", "replacement"]
STAMP = "20261103_120000"
INC_COUNTS = {"inc_prop": 356, "inc_cmd": 158}  # the global tables, which only the staged `.inc` files provide
PAYLOAD_STATES = {"text_only", "real_diff", "-"}


def _log(argv: list[str]) -> None:
    path = os.environ.get("FAKE_SIGLUS_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(argv, ensure_ascii=False) + "\n")


def _stage(names: list[str]) -> None:
    """What the stage held, for a test that checks the build staged the right files."""
    path = os.environ.get("FAKE_SIGLUS_STAGES")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(sorted(names), ensure_ascii=False) + "\n")


def _fail(message: str, pck: str) -> int:
    print(f"{message}: {pck}", file=sys.stderr, flush=True)
    return 2


def _archive(path: Path | str) -> dict:
    """A JSON archive, or `{}` for one the fake did not write (part 1's placeholder bytes)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _rows(path: Path) -> list[list]:
    return _archive(path).get("rows", [])


def _csv_rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def _report(path: str, pck: str, plan: dict) -> int:
    """`test --report-json F P`: the round-trip report. `detail` defaults to what a good archive prints."""
    detail = plan.get("detail")
    if detail is None:
        detail = (f"profile={plan['profile']} same=79 text_only=0 real_diff=0 unavailable=0"
                  if "profile" in plan else "")
    result = {"path": pck, "status": plan.get("status", "PAYLOAD_SAME"), "detail": detail,
              "elapsed": 0.1, "timings": []}
    if "profile" in plan:
        result["profile"] = plan["profile"]  # absent, not null, when the plan has no profile
    Path(path).write_text(json.dumps({"decompile": False, "results": [result]}), encoding="utf-8")
    print(f"{pck}: {result['status']}", flush=True)
    return 0


def _placeholder_tree(base: str, plan: dict) -> int:
    """Part 1's `-x`: one `output_*` folder per `folders`, each with the plan's scenes beside the files the real tool
    writes."""
    scenes = plan.get("scenes", {})
    for k in range(plan.get("folders", 1)):
        folder = Path(base, f"output_{STAMP}_00000000{k}")
        folder.mkdir(parents=True, exist_ok=True)
        for stem, scene in scenes.items():
            target = folder / f"{stem}.ss"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(scene.get("ss", "").encode("cp932"))
            (folder / f"{stem}.dat").write_bytes(b"DAT")
        (folder / "暗号.dat").write_bytes(b"KEY")
        (folder / "Gameexe.ini").write_text("[Game]\n", encoding="cp932")
        (folder / "x.inc").write_text("// inc\n", encoding="cp932")
        print(f"Output: {folder}", flush=True)
        print(f"Extracted original sources: {len(scenes)}", flush=True)
        print(f"Extracted scenes: {len(scenes)}", flush=True)
    return 0


def _built_tree(pck: str, base: str, archive: dict, plan: dict) -> int:
    """The build's `-x`: the archive's own scenes as `.dat` files, in one `output_*` folder.

    When the plan names scenes, their `.ss` is written beside them: the extraction reads a game whose `Scene.pck` is a
    JSON archive (its `counts:` and its scenes), and that archive carries no source text of its own.
    """
    folder = Path(base, f"output_{STAMP}_000000000")
    folder.mkdir(parents=True, exist_ok=True)
    scenes = archive.get("scenes", {})
    for stem, rows in scenes.items():
        (folder / f"{stem}.dat").write_text(json.dumps({"rows": rows}, ensure_ascii=False), encoding="utf-8")
    for stem, scene in plan.get("scenes", {}).items():
        (folder / f"{stem}.ss").write_bytes(scene.get("ss", "").encode("cp932"))
    (folder / "暗号.dat").write_bytes(b"KEY")
    (folder / "x.inc").write_text("// inc\n", encoding="cp932")  # the global tables a repack must keep
    print(f"Output: {folder}", flush=True)
    print(f"Extracted original sources: {len(archive.get('counts', {}))}", flush=True)
    print(f"Extracted scenes: {len(scenes)}", flush=True)
    return 0


def _unpack(pck: str, base: str, plan: dict) -> int:
    if plan.get("fail") == "x":
        return _fail("cannot unpack", pck)
    archive = _archive(pck)
    if archive.get("scenes") is not None and archive:
        return _built_tree(pck, base, archive, plan)
    return _placeholder_tree(base, plan)


def _maps(folder: str, pck: str, plan: dict) -> int:
    """`--const-profile N -m F --angou P`: `<stem>.dat.csv` beside every `.dat` in F the plan names, one path each."""
    if plan.get("fail") == "m":
        return _fail("cannot write the text maps", pck)
    for stem, scene in plan.get("scenes", {}).items():
        if not Path(folder, f"{stem}.dat").is_file():
            continue
        target = Path(folder, f"{stem}.dat.csv")
        with target.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HEADER)
            writer.writerows(scene.get("csv", []))
        print(str(target.resolve()), flush=True)
    return 0


def _apply(stage: str, pck: str, plan: dict) -> int:
    """`-m --apply STAGE --angou P`: write each text map's replacements into its `.dat`, and refuse the rest.

    Measured: a `.dat` with no `.dat.csv` beside it is `textmap: map file not found: <name>.dat.csv` and the call
    exits 1 even though every other scene was applied; a row whose `original` no longer matches is
    `textmap: <scene>.dat: skip index N (text mismatch: ...)` and `textmap: <scene>.dat: 1 mapping errors; .dat was
    not modified`; an index the `.dat` does not have is `textmap: <scene>.dat: index N out of range`.
    """
    folder = Path(stage)
    _stage([path.name for path in folder.iterdir()])
    if plan.get("fail") == "apply":
        return _fail("cannot apply the text maps", pck)
    applied, errors = 0, 0
    mismatch = plan.get("apply_mismatch", {})
    for dat in sorted(folder.glob("*.dat")):
        rows = _rows(dat)
        if not rows:  # `暗号.dat` holds the key table, not a string table: it has no text map
            continue
        text_map = dat.with_name(f"{dat.stem}.dat.csv")
        if not text_map.is_file():
            print(f"textmap: map file not found: {text_map.name}", flush=True)
            errors += 1
            continue
        by_index = {row[0]: row for row in rows}
        changed, failed = 0, 0
        for fields in _csv_rows(text_map)[1:]:
            if not fields:
                continue
            index, original, replacement = int(fields[0]), fields[2], fields[3]
            row = by_index.get(index)
            if row is None:
                print(f"textmap: {dat.name}: index {index} out of range", flush=True)
                failed += 1
            elif row[2] != original or mismatch.get(dat.stem) == index:
                print(f"textmap: {dat.name}: skip index {index} (text mismatch: {row[2]!r} vs {original!r})",
                      flush=True)
                failed += 1
            elif replacement != original:
                row[2] = replacement
                changed += 1
        if failed:
            print(f"textmap: {dat.name}: {failed} mapping errors; .dat was not modified", flush=True)
            errors += failed
            continue
        # Measured: a row written with an empty replacement (a ruby run's extra rows) is dropped from the compiled
        # table, so `-m` never emits it and the built archive holds no such row.
        rows = [row for row in rows if row[2]]
        dat.write_text(json.dumps({"rows": rows}, ensure_ascii=False), encoding="utf-8")
        applied += changed
        if not changed:
            print(f"textmap: {dat.name}: no changes to apply", flush=True)
    total = plan.get("applied", applied)
    if total or "applied" in plan:  # no `applied` line at all when nothing changed, as the tool prints none
        print(f"textmap: applied {total} changes", flush=True)
    if plan.get("apply_map_missing_zero"):  # the line at exit 0, which a build must still refuse
        print("textmap: map file not found: z.dat.csv", flush=True)
        errors = 0
    return 1 if errors else 0


def _readback_map(dat: str, pck: str, plan: dict) -> int:
    """`-m <scene>.dat --angou P`: the CSV beside it, its `original` the text the `.dat` now holds."""
    path = Path(dat)
    rows = [list(row) for row in _rows(path)]
    text = plan.get("readback")
    if text is not None and rows:
        rows[min(range(len(rows)), key=lambda i: rows[i][0])][2] = text
    target = path.with_name(f"{path.stem}.dat.csv")
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows([[index, kind, value, value] for index, kind, value in rows])
    print(str(target.resolve()), flush=True)
    return 0


def _counts_block(counts: dict) -> None:
    print("counts:", flush=True)
    print(f"  inc_prop={counts['inc_prop']}  inc_cmd={counts['inc_cmd']}", flush=True)
    print(f"  scn_name={counts['scn_name']}  scn_data_index={counts['scn_data_index']}  "
          f"scn_data_cnt={counts['scn_data_cnt']}", flush=True)


def _analyze(pck: str, plan: dict) -> int:
    """`-a <archive>`: the header lines and the `counts:` block, measured on 0.5.8."""
    if plan.get("fail") == "a":
        return _fail("cannot analyze", pck)
    counts = _archive(pck).get("counts") or plan.get("counts")
    if not counts:
        return _fail("cannot read the archive's counts", pck)
    print("==== Analyze ====", flush=True)
    print(f"file: {pck}", flush=True)
    print("type: pck", flush=True)
    print("sections: 4", flush=True)
    print(f"const_profile: {plan.get('profile')}", flush=True)
    _counts_block(counts)
    print("read_flags: 8433", flush=True)
    return 0


def _sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _row(start: str, last: str, size: int, payload: str, name: str, ident: str = "-") -> str:
    """One comparison row: `START1 LAST1 SIZE1 START2 LAST2 SIZE2 ID PAYLOAD NAME`."""
    return f"{start}  {last}  {size:>10}  {start}  {last}  {size:>10}  {ident:<9}  {payload:<10}  {name}"


def _compare(orig: str, built: str, plan: dict) -> int:
    """`-a --payload ORIG BUILT`: the measured `==== Compare ====` report, one row per scene whose rows differ."""
    if plan.get("fail") == "payload":
        return _fail("cannot compare", built)
    if plan.get("payload_no_compare"):
        return 0
    before, after = _archive(orig).get("scenes", {}), _archive(built).get("scenes", {})
    differing = [stem for stem in sorted(before) if before[stem] != after.get(stem)]
    overrides = plan.get("payload_overrides", {})
    payloads = {stem: overrides.get(stem, "text_only") for stem in differing}
    sizes = {path: Path(path).stat().st_size for path in (orig, built)}
    print("==== Compare ====", flush=True)
    print(f"file1: {orig}", flush=True)
    print(f"file2: {built}", flush=True)
    print(f"type1: pck  size1={sizes[orig]} (0x{sizes[orig]:08X})", flush=True)
    print(f"type2: pck  size2={sizes[built]} (0x{sizes[built]:08X})", flush=True)
    print(f"sha256_1: {_sha256(orig)}", flush=True)
    print(f"sha256_2: {_sha256(built)}", flush=True)
    print("", flush=True)
    print("Header differences:", flush=True)
    print("  original_source_header_size: 614 -> 358", flush=True)
    print("", flush=True)
    print("Section differences:", flush=True)
    print("START1      LAST1       SIZE1       START2      LAST2       SIZE2       ID         PAYLOAD     NAME",
          flush=True)
    print(f"----------  ----------  ----------  ----------  ----------  ----------  ---------  ----------  {'-' * 40}",
          flush=True)  # the underline 0.5.8 prints under the head
    for position, stem in enumerate(differing):
        print(_row("0x00094417", "0x00095488", 4210, payloads[stem], stem), flush=True)
        if plan.get("payload_blank_row") and position == 0:
            print("", flush=True)  # a blank line inside the table ends a reader that trusts it
    # The embedded source rows: no payload of their own, and the original's script id as `0020/-` in the ID column.
    # Both print `-`, which is why a build counts scene rows by their `same`/`text_only` payload, not by name.
    print(_row("0x004A3D0E", "0x004A4379", 2862, "-", "_000_btn_test.ss"), flush=True)
    print(_row("0x004A437A", "0x004AA2DB", 58139, "-", "Gameexe.ini", "0020/-"), flush=True)
    print("", flush=True)
    totals = {state: sum(1 for payload in payloads.values() if payload == state) for state in PAYLOAD_STATES}
    print(f"scene_data payload: same=0 text_only={totals['text_only']} real_diff={totals['real_diff']} "
          f"unavailable={totals['-']} INCOMPLETE={plan.get('payload_incomplete', 0)}", flush=True)
    return 0


def _repack(stage: str, out: str, plan: dict) -> int:
    """`-c --dat-repack STAGE OUT`: the archive's counts from what is staged, and the scene rows as JSON.

    Measured: the global tables' counts come only from the staged `.inc` files (`356`/`158` with them, `0`/`0`
    without), and nothing but the archive is written.
    """
    folder = Path(stage)
    names = [path.name for path in folder.iterdir()]
    _stage(names)
    if plan.get("fail") == "c":
        return _fail("cannot repack", out)
    for name in sorted(name for name in names if name.lower().endswith(".inc")):
        print(f"IA: {name}", flush=True)
    scenes = {}
    for dat in sorted(folder.glob("*.dat")):
        rows = _rows(dat)
        if rows:  # `暗号.dat` is the key table, not a scene
            scenes[dat.stem] = rows
    print(f"[PARALLEL] LZSS compressing {len(scenes)} scenes...", flush=True)
    if (folder / "暗号.dat").is_file():
        print("OS: 暗号.dat", flush=True)
    counts = {**(INC_COUNTS if any(name.lower().endswith(".inc") for name in names) else
                {"inc_prop": 0, "inc_cmd": 0}),
              "scn_name": len(scenes), "scn_data_index": len(scenes), "scn_data_cnt": len(scenes)}
    Path(out).write_text("" if plan.get("repack_empty") else
                         json.dumps({"counts": counts, "scenes": scenes}, ensure_ascii=False), encoding="utf-8")
    return 0


def _compile(src: str, out: str, plan: dict) -> int:
    """`-c SRC OUT`: an archive of one scene per `.ss` in SRC, its single row the hash of the source that was compiled."""
    folder = Path(src)
    if plan.get("fail") == "compile":
        return _fail("cannot compile", out)
    names = [path.name for path in folder.iterdir()]
    scenes = {path.stem: [[0, 0, hashlib.sha256(path.read_bytes()).hexdigest()]]
              for path in sorted(folder.glob("*.ss"))}
    counts = {**(INC_COUNTS if any(name.lower().endswith(".inc") for name in names) else
                {"inc_prop": 0, "inc_cmd": 0}),
              "scn_name": len(scenes), "scn_data_index": len(scenes), "scn_data_cnt": len(scenes)}
    Path(out).write_text(json.dumps({"counts": counts, "scenes": scenes}, ensure_ascii=False), encoding="utf-8")
    return 0


GEI_NEEDS_KEY = "Gameexe.dat is encrypted with exe angou; missing 暗号.dat/key.txt to derive key"


def _gei_key_lines() -> None:
    """The lines a `--gei` call prints about its key, as the real tool does: one `key source` and one `angou=`."""
    print(f"key source try: {KEY}", flush=True)
    print(f"path=Scene.pck inner=暗号.dat angou={KEY} exe_el=0x1f", flush=True)
    print("0x00 0x11 0x22", flush=True)


def _gei(argv: list[str], plan: dict) -> int:
    """`-x --gei DAT OUT [--angou PCK]` restores `OUT/Gameexe.ini`; `-c --gei DIR DIR` writes `DIR/Gameexe.dat`,
    encrypted when `DIR/暗号.dat` exists. Plan keys: `fail: "gei"` fails both calls, `"gei-compile"` only `-c`;
    `gei_plain` ignores the `暗号.dat`, `gei_empty` writes nothing, `gei_drift` stores a changed text, `gei_exe_key`
    makes `-x` fail with the real tool's decode error unless its `--angou` path is an `.exe`. A `Gameexe.dat` here is JSON."""
    _gei_key_lines()
    if plan.get("fail") == "gei" or (plan.get("fail") == "gei-compile" and "-c" in argv):
        return _fail("gei failed", argv[-1])
    if "-x" in argv:
        dat, out = Path(argv[argv.index("--gei") + 1]), Path(argv[argv.index("--gei") + 2])
        if plan.get("gei_exe_key") and not (("--angou" in argv) and argv[argv.index("--angou") + 1].endswith(".exe")):
            print("Failed to decode Gameexe.dat payload", file=sys.stderr, flush=True)
            return 1
        data = _archive(dat)
        if data.get("encrypted") and "--angou" not in argv:
            print(GEI_NEEDS_KEY, file=sys.stderr, flush=True)
            return 1
        (out / "Gameexe.ini").write_bytes(data.get("ini", "").encode("utf-8"))
        print(f"Wrote: {out / 'Gameexe.ini'}", flush=True)
        return 0
    folder = Path(argv[argv.index("--gei") + 1])
    ini = (folder / "Gameexe.ini").read_bytes().decode("utf-8")
    if plan.get("gei_empty"):  # exits 0 and writes nothing
        return 0
    if plan.get("gei_drift"):  # stores text other than what it read
        ini += "#DRIFT = 1\r\n"
    encrypted = (folder / "暗号.dat").exists() and not plan.get("gei_plain")
    (folder / "Gameexe.dat").write_text(json.dumps({"ini": ini, "encrypted": encrypted}, ensure_ascii=False),
                                        encoding="utf-8")
    print(f"Wrote: {folder / 'Gameexe.dat'}", flush=True)
    return 0


def main(argv: list[str]) -> int:
    _log(argv)
    plan = json.loads(Path(os.environ["FAKE_SIGLUS_PLAN"]).read_text(encoding="utf-8"))
    if "--gei" in argv:
        return _gei(argv, plan)
    if argv[:1] == ["test"]:
        time.sleep(float(plan.get("sleep", 0)))
        return _report(argv[argv.index("--report-json") + 1], argv[-1], plan)
    # The key lines come first, as the real tool prints them at the start of every call that reads the key.
    print(f"key source try: {KEY}", flush=True)
    print(f"key source accepted: {KEY}", flush=True)
    time.sleep(float(plan.get("sleep", 0)))
    time.sleep(float(plan.get("hang", 0)))  # a call that outlives its timeout, with the key already on the pipe
    profile = argv[argv.index("--const-profile") + 1]
    if str(plan.get("profile")) != profile:  # a wrong profile must fail loudly, never extract garbage
        return _fail(f"cannot use --const-profile {profile}: the archive's profile is {plan.get('profile')}",
                     argv[-1])
    if "-x" in argv:
        return _unpack(argv[argv.index("-x") + 1], argv[argv.index("-x") + 2], plan)
    if "-m" in argv:
        if "--apply" in argv:
            return _apply(argv[argv.index("--apply") + 1], argv[argv.index("--angou") + 1], plan)
        target = argv[argv.index("-m") + 1]
        if target.lower().endswith(".dat"):
            return _readback_map(target, argv[argv.index("--angou") + 1], plan)
        return _maps(target, argv[argv.index("--angou") + 1], plan)
    if "-c" in argv:
        if "--dat-repack" not in argv:
            return _compile(argv[-2], argv[-1], plan)
        return _repack(argv[argv.index("--dat-repack") + 1], argv[argv.index("--dat-repack") + 2], plan)
    if "-a" in argv:
        if "--payload" in argv:
            return _compare(argv[argv.index("--payload") + 1], argv[argv.index("--payload") + 2], plan)
        return _analyze(argv[argv.index("-a") + 1], plan)
    return _fail(f"the fake siglus-ssu does not know {argv}", argv[-1])


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
