"""Parsers for the 2022-2025 protocol layouts (all return bpl_convert-style records)."""
import re, unicodedata, warnings
import openpyxl
warnings.filterwarnings("ignore")

def txt(v): return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()
def num(v):
    if v is None or isinstance(v, bool): return None
    if isinstance(v, (int, float)): return float(v)
    t = txt(v).replace(",", ".")
    try: return float(t)
    except ValueError: return None

def cls_of(v):
    """-> (value, plus) from 63, '63.0', '57кг.', '84+', '+84', '120 кг'"""
    if v is None or txt(v) == "": return None, False
    t = txt(v).lower().replace("кг", "").replace("kg", "").replace(".", ",").strip(" ,")
    plus = "+" in t
    m = re.search(r"\d+(?:,\d+)?", t)
    if not m: return None, False
    x = float(m[0].replace(",", "."))
    return x, plus

def attempt(v):
    """-> (weight, failed) ; negative = failed"""
    w = num(v)
    if w is None or w == 0: return (None, False)
    return (abs(w), w < 0)

def sex_of(*vals):
    for v in vals:
        t = txt(v).lower()
        if not t: continue
        if t in ("f", "ж", "жена") or re.match(r"[fw]-[a-z]", t) or t.startswith(("жени", "women")): return "F"
        if t in ("m", "м", "мъж") or re.match(r"m-[a-z]", t) or t.startswith(("мъже", "men")): return "M"
    return None

def division_of(*vals):
    for v in vals:
        t = txt(v).lower()
        if not t: continue
        if re.search(r"sub.?jun|до 18|^18(\.0)?$|-sjr|f-sj|m-sj", t): return "SJR"
        if re.search(r"junior|^jr|до 23|^23(\.0)?$|-jr\b|f-jr|m-jr", t): return "JR"
        m = re.search(r"mast\w* ?(\d)|\bm-?(\d)\b|^(?:f|m)-m(\d)", t)
        if m: return "M" + next(g for g in m.groups() if g)
        if re.fullmatch(r"(?:3[5-9]|4\d|5\d|6\d|7\d)(\.0)?", t):  # age column
            age = int(float(t)); return "M1" if age < 50 else "M2" if age < 60 else "M3"
    return None

def read(path, sheet=None):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    return [list(r) for r in ws.iter_rows(values_only=True)]

LIFT_KEYS = {"squat": ("клек", "squat"), "bench": ("лег", "bench"), "deadlift": ("тяга", "deadlift")}

def header_map(row):
    """Column indexes by meaning from a header row (Bulgarian or Open-Powerlifting style)."""
    cols = {"att": {"squat": [], "bench": [], "deadlift": []}, "best": {}}
    for i, c in enumerate(row):
        t = txt(c).lower()
        if not t: continue
        lift = next((k for k, ws in LIFT_KEYS.items() if any(w in t for w in ws)), None)
        n = re.search(r"([123])", t)
        if lift and n and "best" not in t and "най" not in t and not t.startswith("клас"):
            cols["att"][lift].append((int(n[1]), i)); continue
        if lift and ("best" in t or "най" in t) and "best" not in cols["best"]:
            cols["best"][lift] = i; continue
        if lift and t in ("клек", "лег", "тяга", "м.тяга", "м. тяга") and lift not in cols["best"]:
            cols["best"][lift] = i; continue
        if re.fullmatch(r"(\d) ?опит", t) or re.fullmatch(r"опит ?(\d)", t):
            cols["att"].setdefault("bench", []).append((int(re.search(r"\d", t)[0]), i)); continue
        for key, pat in (("place", r"място|place|класиране|^pl\.?$"), ("name", r"^име$|^name$"), ("sex", r"^пол$|^sex$"),
                         ("club", r"отбор|^клуб$|^club|team$"), ("bw", r"лично тегло|bodyweightkg|^тегло$"),
                         ("class", r"категория|тегл\. кат|weightclasskg|^кат\.?$"),
                         ("div", r"дивизия|^division$"), ("equip", r"екипировка|^equipment$"),
                         ("age", r"години|^age$"), ("total", r"^тотал|^трибой|totalkg|^total"),
                         ("points", r"^точки|^points"), ("result", r"резултат|result")):
            if re.search(pat, t) and key not in cols:
                cols[key] = i; break
    for k in cols["att"]: cols["att"][k] = [i for _, i in sorted(cols["att"][k])][:3]
    return cols

def find_header(rows, need=("name",)):
    for idx, r in enumerate(rows):
        h = header_map(r)
        if all(k in h for k in need) and any(h["att"].values()): return idx, h
    return None, None

def table(rows, start=0, h=None, force=None, eq=None, kind="pl", sheet_div=None):
    """Rows below a header -> records."""
    out = []
    if h is None: idx, h = find_header(rows[start:]); start = start + idx + 1 if idx is not None else len(rows)
    g = lambda r, k: r[h[k]] if k in h and h[k] < len(r) else None
    for r in rows[start:]:
        r = list(r) + [None] * 30
        name = txt(g(r, "name"))
        has_data = any(num(r[i]) for ids in h["att"].values() for i in ids) or num(g(r, "total")) or num(g(r, "result"))
        if not has_data: continue
        if not name or not re.search(r"[A-Za-zА-Яа-я]{2}", name) or name.lower() in ("име", "name"): continue
        lifts = {}
        for lk in ("squat", "bench", "deadlift"):
            idxs = h["att"].get(lk, [])
            atts = [attempt(r[i]) for i in idxs] + [(None, False)] * 3
            best = num(r[h["best"][lk]]) if lk in h["best"] else None
            lifts[lk] = (atts[:3], best)
        tot = num(g(r, "total")) if kind == "pl" else num(g(r, "result")) or num(g(r, "total"))
        wcv, plus = cls_of(g(r, "class"))
        born = None
        out.append(dict(name=name, club=txt(g(r, "club")), bw=num(g(r, "bw")), born=born, lifts=lifts, total=tot,
                        gender=sex_of(g(r, "sex"), g(r, "div"), force), wc=wcv, plus=plus,
                        hint_div=division_of(g(r, "div"), g(r, "age"), sheet_div),
                        eq=eq or (("equipped" if re.search(r"ply|equip|екип", txt(g(r, "equip")).lower()) else "classic") if "equip" in h else None)))
    return out


# ------------------------------------------------------------------ custom layouts
def parse_ipf_xlsm(path, meta):
    out = []
    wb = openpyxl.load_workbook(path, data_only=True)
    for sn in ("Saturday", "Sunday"):
        if sn not in wb.sheetnames: continue
        for r in wb[sn].iter_rows(min_row=5, values_only=True):
            r = list(r) + [None] * 40
            first, last = txt(r[2]), txt(r[3])
            tot = num(r[30])
            if not first or not tot: continue
            def att3(base):
                a = []
                for k in range(3):
                    m, w = txt(r[base + 2 * k]), num(r[base + 2 * k + 1])
                    a.append((w, m == "\u00d7") if w else (None, False))
                return a
            wcv, plus = cls_of(r[8])
            code = txt(r[6]).upper()
            out.append(dict(name=f"{first} {last}", club=txt(r[4]), bw=num(r[7]), born=None,
                            lifts={"squat": (att3(9), num(r[15])), "bench": (att3(16), num(r[22])), "deadlift": (att3(23), num(r[29]))},
                            total=tot, gender=sex_of(code), wc=wcv, plus=plus,
                            hint_div=division_of(r[5]) or None, eq="equipped" if "-EQ" in code or "-SP" in code else "classic"))
    return out

def parse_dup22(path, meta):
    out = []
    rows = read(path, "protokol")
    for r in rows[2:]:
        r = list(r) + [None] * 30
        name = txt(r[3])
        if not name or not num(r[23]) or name.lower() == "име": continue
        grp = txt(r[7])
        wcv, plus = cls_of(r[5])
        def at(b, best):   # this protocol does not mark failed lifts: a weight above the best lift failed
            a = [attempt(r[b + k]) for k in range(3)]
            return [(w, bool(best and w and w > best)) for w, _ in a]
        bs, bb, bd = num(r[11]), num(r[16]), num(r[21])
        out.append(dict(name=name, club=txt(r[4]), bw=num(r[6]), born=None,
                        lifts={"squat": (at(8, bs), bs), "bench": (at(13, bb), bb), "deadlift": (at(18, bd), bd)},
                        total=num(r[23]), gender=sex_of(grp), wc=wcv, plus=plus, hint_div=division_of(grp), eq="equipped"))
    return out

def parse_has22(path, meta):
    out = []
    rows = read(path, "протокол"); eq = "classic"
    for i, r in enumerate(rows):
        r = list(r) + [None] * 20
        t = [txt(x) for x in r if txt(x)]
        if len(t) < 3 and t and "екип" in t[0].lower() and "без" not in t[0].lower(): eq = "equipped"
        if len(t) < 3 and t and "без" in t[0].lower(): eq = "classic"
        name = txt(r[6])
        if not name or not num(r[13]) or name.lower() == "име": continue
        grp = txt(r[2]); wcv, plus = cls_of(r[5])
        out.append(dict(name=name, club=txt(r[7]), bw=num(r[9]), born=None,
                        lifts={"bench": ([attempt(r[10 + k]) for k in range(3)], num(r[13]))},
                        total=num(r[13]), gender=sex_of(grp), wc=wcv, plus=plus, hint_div=division_of(grp), eq=eq))
    return out

def parse_generic(path, meta, sheets=None, eq_by_sheet=None, **kw):
    out = []
    for sn in (sheets or [None]):
        rows = read(path, sn)
        idx, h = find_header(rows)
        if idx is None: continue
        eq = (eq_by_sheet or {}).get(sn)
        out += table(rows, idx + 1, h, kind=meta["kind"], eq=eq, **kw)
    return out

NEW = [  # file-name fragment (NFC, lower) -> (parser, meta, kwargs)
 ("championships-ipf-gl-example", parse_ipf_xlsm, dict(name="Републиканско първенство III кръг 2023 – Дупница", date="2023-07-01", loc="Дупница", kind="pl", division="raw"), {}),
 ("kardjali_2023", parse_generic, dict(name="Републиканско първенство 2023 – Кърджали", date="2023-04-04", loc="Кърджали", kind="pl", division="raw"), {}),
 ("кърджали - 3-ти-кръг", parse_generic, dict(name="Републиканско първенство 2025 – III кръг – Кърджали", date="2025-09-19", loc="Кърджали", kind="pl", division="raw"), {}),
 ("горна оряховица 2025", parse_generic, dict(name="Републиканско първенство 2025 – I кръг – Горна Оряховица", date="2025-04-11", loc="Горна Оряховица", kind="pl", division="equipped"), {}),
 ("дупница 02-03", parse_dup22, dict(name="Републиканско първенство 2022 – II кръг – Дупница", date="2022-07-02", loc="Дупница", kind="pl", division="equipped"), {}),
 ("хасков 28", parse_has22, dict(name="Републиканско първенство 2022 – I кръг – вдигане от лег – Хасково", date="2022-05-28", loc="Хасково", kind="bench", division="raw"), {}),
 ("варна 2025", parse_generic, dict(name="Републиканско първенство 2025 – II кръг – вдигане от лег – Варна", date="2025-04-30", loc="Варна", kind="bench", division="raw"), {"sheets": ["Жени", "Мъже", "Екип"], "eq_by_sheet": {"Жени": "classic", "Мъже": "classic", "Екип": "equipped"}}),
]
def new_for(fname):
    f = unicodedata.normalize("NFC", fname).lower()
    return next(((p, m, kw) for key, p, m, kw in NEW if key in f), None)
