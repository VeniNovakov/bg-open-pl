#!/usr/bin/env python3
"""Refresh the snapshot of Bulgarian records set abroad (EPF / IPF), from OpenPowerlifting.

A batch job, not part of the web app. It requests each records page, parses it in memory, and
writes ONE JSON snapshot (default data/external/opl_records.json) that the API serves. The app
never calls OpenPowerlifting, so it keeps working, with the last good snapshot, when this job or
the site is down. Records set at BulgarianPF meets are skipped: the app computes those itself.

Safe to run on a schedule (cron, a CI job, a container job):
  * the snapshot is replaced atomically (temp file + rename); readers never see a half file
  * a page that fails after retries keeps its sections from the previous snapshot, flagged stale
  * nothing is written if the new snapshot has under 60% of the previous record count, or none
  * the previous snapshot is kept next to it as opl_records.prev.json
  * exit code 0 = all pages fresh, 1 = written but some pages stale, 2 = not written / bad setup

    python scripts/fetch_opl_records.py --dry-run               # print the URLs only
    python scripts/fetch_opl_records.py --debug                 # also say what each page contained
    python scripts/fetch_opl_records.py                         # raw + single
    python scripts/fetch_opl_records.py --equipment raw         # only classic

Set BGOPL_CONTACT (an email or URL) so the site operators can reach you; it goes into the
User-Agent and is never stored in the repository. robots.txt is honoured and requests are spaced
out. OpenPowerlifting data is open; the Records page credits and links to them.

The parser reads the pages' HTML tables generically (heading, then rows of class / rank / lifter
/ kg / date / federation) and was written without seeing the markup. If a page yields nothing,
run with --debug and send me the output.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

BASE = "https://www.openpowerlifting.org"
FEDERATION = "bulgarianpf"
# OpenPowerlifting age page -> (local division, title)
AGE_PAGES = [
    ("13-15", "SJR", "Sub-junior 13-15"), ("16-17", "SJR", "Sub-junior 16-17"),
    ("18-19", "SJR", "Sub-junior 18-19"), ("20-23", "JR", "Junior 20-23"),
    ("40-49", "M1", "Masters 1, 40-49"), ("50-59", "M2", "Masters 2, 50-59"),
    ("60-69", "M3", "Masters 3, 60-69"), ("70-79", "M4", "Masters 4, 70-79"),
    ("over80", "M5", "Masters 5, 80+"),
]
EQUIPMENT = {"raw": "classic", "single": "equipped"}
KINDS = ["squat", "bench", "deadlift", "total"]
OUT_DEFAULT = os.environ.get("BGOPL_EXTERNAL_RECORDS", "data/external/opl_records.json")
MIN_KEEP = 0.6
RETRIES = 3


class Job:
    def __init__(self, equipment: str, sex: str, age: str | None):
        self.equipment, self.sex, self.age = equipment, sex, age
        women = "/women" if sex == "F" else ""
        if age is None:
            self.url = f"{BASE}/records/{equipment}/ipf-classes/{FEDERATION}{women}"
            self.division, self.title = "", "All ages (IPF classes)"
        else:
            self.url = f"{BASE}/records/{equipment}/ipf-classes/{FEDERATION}{women}/{age}"
            _, self.division, name = next(a for a in AGE_PAGES if a[0] == age)
            self.title = f"{name} (IPF classes)"

    @property
    def label(self) -> str:
        return f"{self.equipment} {'women' if self.sex == 'F' else 'men'} {self.age or 'all ages'}"


def jobs_for(equipment: list[str]) -> list[Job]:
    return [Job(eq, sex, age) for eq in equipment for sex in ("M", "F")
            for age in [None] + [a[0] for a in AGE_PAGES]]


# ---- HTML table reading ---------------------------------------------------------------------

class Table:
    def __init__(self, heading: str):
        self.heading = heading
        self.rows: list[list[tuple[str, list[str]]]] = []  # row -> [(text, hrefs)]


class Tables(HTMLParser):
    """Collects every <table> with the closest heading text before it."""

    HEADINGS = {"h1", "h2", "h3", "h4", "h5", "caption", "summary", "legend"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[Table] = []
        self._heading_text = ""
        self._in_heading = 0
        self._table: Table | None = None
        self._row: list[tuple[str, list[str]]] | None = None
        self._cell: list[str] | None = None
        self._hrefs: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.HEADINGS:
            self._in_heading += 1
            if self._table is None:
                self._heading_text = ""
        elif tag == "table":
            self._table = Table(self._heading_text.strip())
            self.tables.append(self._table)
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell, self._hrefs = [], []
        elif tag == "a" and self._cell is not None:
            href = dict(attrs).get("href")
            if href:
                self._hrefs.append(href)

    def handle_endtag(self, tag):
        if tag in self.HEADINGS and self._in_heading:
            self._in_heading -= 1
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append((re.sub(r"\s+", " ", "".join(self._cell)).strip(), self._hrefs))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            if self._row:
                self._table.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self._table = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)
        elif self._in_heading and self._table is None:
            self._heading_text += " " + data


def kind_of(text: str) -> str | None:
    t = text.lower()
    for k in KINDS:
        if k in t:
            return k
    if "dead" in t:
        return "deadlift"
    return None


CLASS_RE = re.compile(r"^\d+(\.\d+)?\+?$")


def parse_page(html: str) -> tuple[dict[str, list[dict]], list[str]]:
    """-> ({kind: [record,...]}, notes). Only rank 1 of each class, only EPF/IPF records."""
    p = Tables()
    p.feed(html)
    out: dict[str, list[dict]] = {}
    notes = [f"{len(p.tables)} tables"]
    seen: set[str] = set()
    for t in p.tables:
        header = [c[0] for c in t.rows[0]] if t.rows else []
        head_text = t.heading + " " + " ".join(header)
        kind = kind_of(t.heading) or kind_of(" ".join(header))
        if kind is None:
            notes.append(f"skipped table {t.heading!r} (no lift name)")
            continue
        low = head_text.lower()
        # Lift tables come twice: Full Power first, then All Events. Total only once.
        if "all events" in low or (kind != "total" and kind in seen and "full power" not in low):
            notes.append(f"skipped {kind} (all events)")
            continue
        seen.add(kind)
        found = skipped_bpf = 0
        for row in t.rows[1:]:
            if len(row) < 4 or not CLASS_RE.match(row[0][0]) or row[1][0] != "1":
                continue
            lifter = next((c for c in row if any(h.startswith("/u/") for h in c[1])), None)
            meet = next((h for c in row for h in c[1] if re.match(r"^/m/[^/]+/\w+", h)), None)
            if not lifter or not meet:
                continue
            after = row[row.index(lifter) + 1:]
            kg = next((float(c[0].replace(",", "")) for c in after
                       if re.fullmatch(r"\d+(\.\d+)?", c[0].replace(",", ""))), None)
            date = next((c[0] for c in row if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[0])), None)
            code = meet[len("/m/"):].strip("/")
            fed = code.split("/")[0].upper()
            if kg is None or date is None:
                continue
            if fed == "BULGARIANPF":
                skipped_bpf += 1
                continue
            if fed not in ("EPF", "IPF"):
                notes.append(f"unexpected federation {fed} for {lifter[0]}")
                continue
            out.setdefault(kind, []).append(
                {"class": row[0][0], "kg": kg, "lifter": lifter[0], "date": date, "meet": code})
            found += 1
        notes.append(f"{kind}: {found} abroad, {skipped_bpf} BulgarianPF")
    return out, notes


# ---- snapshot -------------------------------------------------------------------------------

def class_key(label: str) -> float:
    return float(label.rstrip("+")) + (1000 if label.endswith("+") else 0)


def section_json(job: Job, found: dict[str, list[dict]], fetched_at: str) -> dict | None:
    rows: dict[str, dict] = {}
    for kind, recs in found.items():
        for r in recs:
            rows.setdefault(r["class"], {})[kind] = {
                "kg": r["kg"], "lifter": r["lifter"], "date": r["date"],
                "fed": r["meet"].split("/")[0].upper(), "meet": r["meet"],
            }
    if not rows:
        return None
    return {
        "key": job.label, "sex": job.sex, "equipment": EQUIPMENT[job.equipment],
        "division": job.division, "title": job.title, "fetched_at": fetched_at, "stale": False,
        "rows": [{"label": c, "records": rows[c]} for c in sorted(rows, key=class_key)],
    }


def count(sections: list[dict]) -> int:
    return sum(len(r["records"]) for s in sections for r in s["rows"])


def read_snapshot(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def fetch(url: str, agent: str) -> str:
    """GET with retries on timeouts and 5xx; a 4xx is final."""
    last: Exception | None = None
    for attempt in range(RETRIES):
        if attempt:
            time.sleep(5 * 2 ** attempt)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": agent, "Accept": "text/html"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise
            last = e
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
    assert last is not None
    raise last


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--equipment", action="append", choices=list(EQUIPMENT),
                    help="URL segment (repeatable; default raw and single)")
    ap.add_argument("--out", default=OUT_DEFAULT, help=f"snapshot file (default {OUT_DEFAULT})")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between requests (default 3)")
    ap.add_argument("--dry-run", action="store_true", help="print the URLs and stop")
    ap.add_argument("--debug", action="store_true", help="print what each page contained")
    ap.add_argument("--stdout", action="store_true", help="print the snapshot instead of writing it")
    args = ap.parse_args()

    equipment = args.equipment or ["raw", "single"]
    jobs = jobs_for(equipment)
    if args.dry_run:
        for j in jobs:
            print(f"{j.label:32} {j.url}")
        print(f"\n{len(jobs)} pages")
        return 0

    contact = os.environ.get("BGOPL_CONTACT", "").strip()
    if not contact:
        print("Set BGOPL_CONTACT to an email or URL first (it goes into the User-Agent).", file=sys.stderr)
        return 2
    agent = f"bgopl-records-fetcher/1.0 (+{contact})"

    robots = urllib.robotparser.RobotFileParser()
    try:
        req = urllib.request.Request(f"{BASE}/robots.txt", headers={"User-Agent": agent})
        with urllib.request.urlopen(req, timeout=30) as r:
            robots.parse(r.read().decode("utf-8", "replace").splitlines())
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"Could not read robots.txt ({e}); not fetching anything.", file=sys.stderr)
        return 2

    out = Path(args.out)
    previous = read_snapshot(out)
    old_sections = {s["key"]: s for s in (previous or {}).get("sections", []) if "key" in s}
    now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()

    sections: list[dict] = []
    problems: list[str] = []
    for i, j in enumerate(jobs):
        reason = None
        section = None
        if not robots.can_fetch(agent, j.url):
            reason = "disallowed by robots.txt"
        else:
            if i:
                time.sleep(args.delay)
            try:
                found, notes = parse_page(fetch(j.url, agent))
                n = sum(len(v) for v in found.values())
                print(f"[{i + 1}/{len(jobs)}] {j.label}: {n} abroad records")
                if args.debug or (n == 0 and not any("BulgarianPF" in x for x in notes)):
                    for note in notes:
                        print("      ", note)
                section = section_json(j, found, now)
            except urllib.error.HTTPError as e:
                reason = f"HTTP {e.code} ({j.url})"
            except (urllib.error.URLError, TimeoutError) as e:
                reason = f"{e} ({j.url})"
        if reason:
            problems.append(f"{j.label}: {reason}")
            if j.label in old_sections:
                section = {**old_sections[j.label], "stale": True}
        if section:
            sections.append(section)

    snapshot = {"generated_at": now, "source": "https://www.openpowerlifting.org",
                "stale_pages": len(problems), "sections": sections}
    new_n, old_n = count(sections), count((previous or {}).get("sections", []))
    print(f"\n{len(sections)} sections, {new_n} records (previous {old_n}), {len(problems)} stale or failed pages")
    for p in problems:
        print("  ", p)
    if new_n == 0 or (old_n and new_n < MIN_KEEP * old_n):
        print("Snapshot looks wrong (empty or much smaller than before); NOT written.", file=sys.stderr)
        return 2
    text = json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n"
    if args.stdout:
        print(text)
        return 1 if problems else 0
    out.parent.mkdir(parents=True, exist_ok=True)
    if previous is not None:
        out.with_suffix(".prev.json").write_text(json.dumps(previous, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp = out.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, out)
    print(f"wrote {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
