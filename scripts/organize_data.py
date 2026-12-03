"""Reorganise data/ using scripts/data_manifest.csv.  Dry run by default; --apply moves files.

    data/results/    standard-layout protocols (what the parser reads)
    data/source/     other layouts, waiting for conversion
    data/reference/  records / norms tables (not meets)

New name: YYYY-MM-DD_<city>_<event>[_<part>].<ext>   (reference files: <event>.<ext>)
Nothing is deleted or overwritten; files are only moved. Run from the repo root.
"""
import argparse, csv, shutil, unicodedata
from pathlib import Path

def new_name(r, ext):
    if r["folder"] == "reference":
        return f'{r["event"]}{ext}'
    return "_".join(x for x in (r["date"], r["city"], r["event"], r["part"]) if x) + ext

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data"); ap.add_argument("--apply", action="store_true")
    a = ap.parse_args(); data = Path(a.data)
    # new protocols may sit in data/ or already in data/source/
    by_old = {unicodedata.normalize("NFC", p.name).lower(): p
              for folder in (data, data / "source") if folder.is_dir()
              for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")}
    rows = list(csv.DictReader(open(Path(__file__).with_name("data_manifest.csv"), encoding="utf-8")))
    used, plan = set(), []
    for r in rows:
        src = by_old.get(unicodedata.normalize("NFC", r["old_name"]).lower())
        if src is None:
            print(f"skip (not in data/): {r['old_name']}"); continue
        dst = data / r["folder"] / new_name(r, src.suffix.lower())
        if src == dst:
            continue
        if dst in used or dst.exists():
            raise SystemExit(f"name clash: {dst}")
        used.add(dst); plan.append((src, dst, r))
    left = set(by_old.values()) - {s for s, _, _ in plan}
    for s, d, _ in plan:
        print(f"{s.name}\n   -> {d.relative_to(data)}")
    for s in sorted(left):
        print(f"NOT IN MANIFEST (left alone): {s.name}")
    if a.apply:
        for s, d, _ in plan:
            d.parent.mkdir(parents=True, exist_ok=True); shutil.move(str(s), str(d))
        print(f"moved {len(plan)} files")
    else:
        print(f"dry run: {len(plan)} files would move; use --apply")
main()
