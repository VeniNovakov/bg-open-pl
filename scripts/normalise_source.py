"""Convert data/source/* (old layouts) into standard-layout xlsx, one file per meet.
usage: normalise.py <repo_root_with_src> <source_dir> <out_dir> <manifest.csv>
Needs bpl_convert.py (readers, std_name, std_club) next to it."""
import sys, csv, os, re, unicodedata, collections
from decimal import Decimal
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, sys.argv[1] + "/src")
import openpyxl
from openpyxl.styles import Font
import bpl_convert as B
import parse_new as PN
from bgopl.points import ipf_gl_points

ROOT, SRC, OUT, MAN = sys.argv[1:5]
B.MEETS += [
 ("2026_06_m_v2",   dict(mid="2026-nsa-bp",  name="Bench Press NSA 2026 – София", date="2026-05-30", loc="София", kind="bench", division="raw", gender="M")),
 ("2026_06_m-eq_v2",dict(mid="2026-nsa-bp",  division="equipped", gender="M")),
 ("2026_06_w_v2",   dict(mid="2026-nsa-bp-w",name="Bench Press NSA 2026 – жени – София", date="2026-05-31", loc="София", kind="bench", division="raw", gender="F")),
 ("2025_12_06",     dict(mid="2025-dupnitsa", name="Републиканско първенство – Дупница", date="2025-12-06", loc="Дупница", kind="pl", division="raw", best_only=True, nopoints=True)),
]
PARTIAL = {"2011-10-08_gorna-oryahovitsa_national-r3.xlsx", "2014-03-01_gorna-oryahovitsa_national-r1.xlsx", "2025-12-06_dupnitsa_meet.xlsx"}

def parse_2025_12(path, m):
    out = []
    for ws in openpyxl.load_workbook(path, data_only=True).worksheets:
        g = "F" if "жени" in ws.title.lower() else "M"; wc = None; born_hint = None
        for r in ws.iter_rows(values_only=True):
            r = list(r) + [None] * 8
            t = str(r[1] or "").strip()
            if not t: continue
            if re.fullmatch(r"\d+\s*кг\+?", t.lower()) or re.fullmatch(r"\d+\+\s*кг", t.lower()):
                wc = float(re.search(r"\d+", t)[0]); plus = "+" in t; continue
            if re.search(r"до\s*\d+г|над|open|жени|мъже", t.lower()) and r[3] is None: 
                born_hint = t; continue
            if r[2] == "клуб" or not isinstance(r[3], (int, float)): continue
            num = lambda v: float(v) if isinstance(v, (int, float)) else None
            lifts = {k: ([(None, False)] * 3, num(v)) for k, v in zip(("squat", "bench", "deadlift"), r[4:7])}
            out.append(dict(name=t, club=r[2], bw=r[3] / 1000 if r[3] > 400 else r[3], born=None, lifts=lifts, total=num(r[7]),
                            gender=g, wc=wc, plus=plus, hint=born_hint))
    return out
os.makedirs(OUT, exist_ok=True)
HEAD = ["Място", None, "Отбор", "Дивизия", "Лично тегло", "Категория"]
for lab, best in (("Клек", "Най-добър клек"), ("Лег", "Най-добър лег"), ("М.тяга", "Най-добра тяга")):
    HEAD += [f"{lab}-1", f"{lab}-2", f"{lab}-3", best]
HEAD += ["Тотал КГ", "IPF GL точки", "Точки за отбор"]

man = [r for r in csv.DictReader(open(MAN, encoding="utf-8"))]
def newname(r): return "_".join(x for x in (r["date"], r["city"], r["event"]) if x) + ".xlsx"
# which source files are convertible old layouts
todo = collections.OrderedDict()
for r in man:
    if r["folder"] != "source": continue
    want = "_".join(x for x in (r["date"], r["city"], r["event"], r["part"]) if x)
    nfc = lambda f: unicodedata.normalize("NFC", f)
    fn = next((f for f in os.listdir(SRC) if os.path.splitext(nfc(f))[0] == want or nfc(f) == nfc(r["old_name"])), None)
    if fn is None: continue
    todo.setdefault(newname(r), []).append((r, fn))

old_by_new = {}   # new source name -> manifest old name (for meta lookup through meet_for)
for r in man: old_by_new[r["old_name"]] = r

def meta_for(r):
    new = PN.new_for(r["old_name"])
    return new[1] if new else B.meet_for(r["old_name"])

# learn given names like bpl_convert.main does
parsed = {}
for out, items in todo.items():
    for r, fn in items:
        m = meta_for(r)
        if not m: continue
        new = PN.new_for(r["old_name"])
        if new:
            recs, layout = new[0](os.path.join(SRC, fn), m, **new[2]), "NEW"
        elif fn.startswith("2025-12"):
            recs, layout = parse_2025_12(os.path.join(SRC, fn), m), "NEW"
        else:
            recs, layout = B.parse_file(os.path.join(SRC, fn), m)
        parsed[(out, fn)] = (m, recs, layout)
for _, (m, recs, _l) in parsed.items():
    for x in recs:
        toks = re.sub(r"[.\s]+", " ", str(x["name"])).strip().split()
        toks = [B.lat_word_to_cyr(t) if B.is_latin(t) else t for t in toks]
        if len(toks) == 2:
            a_, b_ = B.SUR_CYR.search(toks[0]), B.SUR_CYR.search(toks[1])
            if a_ and not b_: B.GIVEN.add(B.FIRST_FIX.get(toks[1].title(), toks[1].title()).lower())
            if b_ and not a_: B.GIVEN.add(B.FIRST_FIX.get(toks[0].title(), toks[0].title()).lower())

def division_for(born, year):
    if not born: return "Open"
    age = year - born
    if age <= 18: return "SJR"
    if age <= 23: return "JR"
    if age >= 40: return "M1" if age < 50 else "M2" if age < 60 else "M3"
    return "Open"

def cell(w, fail):
    if w is None: return None
    return -float(w) if fail else float(w)

# Different people who share a name: the label (usually the club) is added to the name, so each
# gets a profile of their own. Rules live in athlete_aliases.csv next to this script.
ALIAS_RULES = list(csv.DictReader(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                    "athlete_aliases.csv"), encoding="utf-8")))
def aliased(name, club, born):
    c = (club or "").strip(" ;").lower()
    for r in ALIAS_RULES:
        if r["name"].strip().lower() != name.lower(): continue
        if r["club"].strip() and r["club"].strip().lower() != c: continue
        if r["born"].strip() and str(born or "").strip() != r["born"].strip(): continue
        return f"{name} ({r['label'].strip()})"
    return name

def same_person(a, b):
    """The same name twice in one meet is one lifter unless something contradicts it.
    Identical lifts mean the same result listed twice (a club typed differently, a rounded
    bodyweight); different lifts or birth years mean two people who share a name."""
    if a["born"] and b["born"] and str(a["born"]) != str(b["born"]): return False
    pairs = [(x, y) for x, y in zip(a["bests"], b["bests"]) if x is not None and y is not None]
    if pairs: return all(x == y for x, y in pairs)
    if a["club"] and b["club"] and a["club"] != b["club"]: return False
    return not (a["bw"] and b["bw"] and abs(a["bw"] - b["bw"]) > 1.0)

report = []
for out, items in todo.items():
    rows, title, date = [], None, None
    seen = {}
    notes = set()
    for r, fn in items:
        key = (out, fn)
        if key not in parsed: report.append((out, fn, "NO META")); continue
        m, recs, layout = parsed[key]
        title = title or m["name"]; date = m["date"] if not r["date"] else r["date"]
        year = int(date[:4]); file_eq = "equipped" if m["division"] == "equipped" else "classic"
        if m["kind"] == "bench": notes.add("bench")
        for x in recs:
            cyr, lat = B.std_name(x["name"])
            if not cyr or len(B.nkey(cyr)) < 4: continue
            wc = x.get("wc")
            eq = x.get("eq") or file_eq
            explicit = PN.new_for(r["old_name"]) is not None
            g = (m.get("gender") or (x.get("gender") if explicit else None) or B.gender_from_name(cyr)
                 or x.get("gender") or ("F" if wc in B.F_SET else "M" if wc in B.M_SET else "M"))
            bw = x["bw"] or None
            if wc:
                if g == "F" and wc == 62: wc = 63
            elif bw: wc = B.ipf_class(g, bw)
            plus = bool(x.get("plus"))
            L = x["lifts"]
            club_key = (B.std_club(x["club"]) or "").strip(" ;")
            def best_of(lk):
                atts, best = L.get(lk, ([(None, False)] * 3, None))
                goods = [w for w, f in atts if w is not None and not f]
                return best if best is not None else (max(goods) if goods else None)
            me = dict(born=x.get("born"), club=club_key, bw=bw,
                      bests=[best_of(lk) for lk in ("squat", "bench", "deadlift")])
            k = (B.nkey(cyr), g, eq)
            if any(same_person(me, other) for other in seen.setdefault(k, [])): continue
            seen[k].append(me)
            lifts = {}
            for lk in ("squat", "bench", "deadlift"):
                atts, best = L.get(lk, ([(None, False)] * 3, None))
                if m["kind"] == "bench" and lk != "bench": atts, best = [(None, False)] * 3, None
                goods = [w for w, f in atts if w is not None and not f]
                b = best if best is not None else (max(goods) if goods else None)
                # an attempt heavier than the protocol's own best lift cannot have been good
                atts = [(w, f or bool(b and w and w > b)) for w, f in atts[:3]]
                lifts[lk] = ([cell(w, f) for w, f in atts] + [None] * 3)[:3], b
            bests = [lifts[k2][1] for k2 in ("squat", "bench", "deadlift")]
            total = x["total"]
            if m["kind"] == "bench": total = lifts["bench"][1]
            elif total is None and all(bests): total = sum(bests)
            if not total or (m["kind"] != "bench" and not all(bests)): total = None
            club = (B.std_club(x["club"]) or "").strip(" ;")
            guest = B.low(x["club"]) == "izvynkl."
            rows.append(dict(hint=x.get("hint"), hint_div=x.get("hint_div"), nopoints=m.get("nopoints"), name=aliased(cyr, club, x.get("born")), club=club, g=g, eq=eq, bw=bw, wc=wc, plus=plus, born=x.get("born"),
                             lifts=lifts, total=total, guest=guest, year=year, kind=m["kind"]))
    if not rows:
        report.append((out, 0, "skipped (nothing parsed)")); continue
    # places
    groups = collections.defaultdict(list)
    for q in rows: groups[(q["g"], q["eq"], q["wc"], q["plus"], q["hint"] or "")].append(q)
    for gk, gl in groups.items():
        ranked = sorted((q for q in gl if q["total"] and not q["guest"]), key=lambda q: (-q["total"], q["bw"] or 999))
        for i, q in enumerate(ranked, 1): q["place"] = i
        for q in gl:
            if "place" not in q: q["place"] = None if q["guest"] else "DQ"
    for q in rows:
        by = B.born_year(q["born"], q["year"]); by = int(by) if by else None
        q["div"] = q["hint_div"] or division_for(by, q["year"])
        if q.get("hint"):
            h = q["hint"].lower(); q["div"] = "SJR" if "18" in h else "JR" if "23" in h else "Open"
        q["pts"] = None
        if q["total"] and q["bw"] and not q["guest"] and not q["nopoints"]:
            p = ipf_gl_points(q["g"], q["eq"], Decimal(str(q["bw"])), Decimal(str(q["total"])),
                              "B" if q["kind"] == "bench" else "SBD")
            q["pts"] = float(round(p, 2)) if p is not None else None
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Протокол"
    ws.append([title]); ws.append(["БФСТ", date, "B" if "bench" in notes else None]); ws.append([])
    ws.append(HEAD)
    for c in ws[4]: c.font = Font(bold=True)
    order = sorted(groups, key=lambda k: (0 if k[0] == "F" else 1, 0 if k[1] == "classic" else 1,
                                          k[4], (k[2] or 0) + (1000 if k[3] else 0)))
    last = None
    for gk in order:
        g, eq, wc, plus, hint = gk
        sec = ("Жени" if g == "F" else "Мъже") + (f" - {hint}" if hint else "") + (" - екипиран" if eq == "equipped" else "")
        if sec != last: ws.append([None, sec]); last = sec
        if wc: ws.append([f"{int(wc) if float(wc).is_integer() else wc}+" if plus else wc])
        for q in sorted(groups[gk], key=lambda q: (q["place"] if isinstance(q["place"], int) else 999, q["name"])):
            lab = "n/a" if q["guest"] else (None if not wc else (f"{int(wc)}+" if plus else wc))
            row = [q["place"], q["name"], q["club"] or None, q["div"], q["bw"], lab]
            for lk in ("squat", "bench", "deadlift"):
                a, b = q["lifts"][lk]; row += a + [b]
            row += [q["total"], q["pts"], None]
            ws.append(row)
    for col, w in zip("ABCDEF", (8, 28, 24, 10, 12, 11)): ws.column_dimensions[col].width = w
    ws.freeze_panes = "A5"
    sub = "partial" if out in PARTIAL else "results"
    os.makedirs(os.path.join(OUT, sub), exist_ok=True)
    wb.save(os.path.join(OUT, sub, out))
    report.append((out, len(rows), sub))
for r in report: print(r)
