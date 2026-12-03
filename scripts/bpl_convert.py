#!/usr/bin/env python3
"""
Convert BPL (powerlifting-bg.com) protocol spreadsheets into the app's export JSON
(version 1: athletes / meets / results) and standardize them:
  * names -> Cyrillic "Име Фамилия" (nameLatin = Latin "Firstname Surname")
  * clubs -> one canonical Cyrillic name per club (also applied to the merged file)
  * meet dates/places taken from the protocol titles
  * failed attempts = struck-through cells, "x"/"х" marks or negative numbers

Layouts handled:
  GL   – Goodlift / "European Powerlifting" exports (DETAILED SCORESHEET, SCORESHEET)
  CYR  – hand-made 2014 protocol (клек/лег/тяга + 1/2/3 sub-header, no bodyweight)
  ODS  – 2015 1st round (.ods, "ИМЕ И ФАМИЛИЯ", "ЛИЧНО ТЕГЛО")

Usage:
  pip install openpyxl xlrd==2.0.1 odfpy pandas
  python bpl_convert.py --dir bpl_files --merge export.json -o merged.json
"""
import argparse, datetime as dt, difflib, hashlib, json, os, random, re, string, sys, time, unicodedata

# ------------------------------------------------------------------ meets
# key = distinctive part of the file name (NFC, lower-case); several files can share one meet id.
# kind: pl = full powerlifting, bench = bench press only
MEETS = [
    ("haskovo_women",          dict(mid="2010-haskovo",   name="Републиканско първенство III кръг – жени", date="2010-10-09", loc="Хасково", kind="pl", division="equipped", gender="F")),
    ("protokol-11",            dict(mid="2011-go-1",      name="15 ДЛОШ I кръг – Горна Оряховица", date="2011-04-02", loc="Горна Оряховица", kind="pl", division="equipped", gender="M")),
    ("protokol_women",         dict(mid="2011-go-1",      gender="F")),
    ("mladeji-kraino",         dict(mid="2011-go-jr",     name="IV ДЛШ младежи и девойки – Горна Оряховица", date="2011-04-30", loc="Горна Оряховица", kind="pl", division="equipped")),
    ("maje-leg",               dict(mid="2011-sofia-bp",  name="15 ДЛОШ II кръг – вдигане от лег – София", date="2011-05-21", loc="София", kind="bench", division="equipped", gender="M")),
    ("jeni-leg",               dict(mid="2011-sofia-bp",  gender="F")),
    ("protokol-kupa-bg",       dict(mid="2011-kupa",      name="Купа България 2011 – София", date="2011-09-24", loc="София", kind="pl", division="equipped")),
    ("протокол-трети-кръг",    dict(mid="2011-go-3",      name="Републиканско първенство III кръг 2011 – Горна Оряховица", date="2011-10-08", loc="Горна Оряховица", kind="pl", division="equipped", gender="M", best_only=True)),
    ("протокол-жени-трети",    dict(mid="2011-go-3",      gender="F", best_only=True)),
    ("protokoli-1-krag",       dict(mid="2012-go-1",      name="16 ДЛОШ I кръг – Горна Оряховица", date="2012-03-17", loc="Горна Оряховица", kind="pl", division="equipped")),
    ("младежи-и-девойки",      dict(mid="2012-dupnica-jr",name="7 ДЛОШ младежи и девойки – Дупница", date="2012-04-28", loc="Дупница", kind="pl", division="equipped")),
    ("19.05-bez-ekip",         dict(mid="2012-go-bp",     name="16 ДЛОШ II кръг – вдигане от лег – Горна Оряховица", date="2012-05-19", loc="Горна Оряховица", kind="bench", division="raw")),
    ("20.05-leg-s-ekip",       dict(mid="2012-go-bp",     division="equipped")),
    ("kupa_bulgaria",          dict(mid="2012-kupa",      name="Купа България 2012 – Дупница", date="2012-09-15", loc="Дупница", kind="pl", division="equipped")),
    ("протокол-1-кръг",        dict(mid="2014-1",         name="Републиканско първенство 2014 – I кръг", date="2014-03-01", date_exact=False, loc="", kind="pl", division="equipped")),
    ("bez-ekip-2014",          dict(mid="2014-sofia-bp",  name="Републиканско първенство 2014 – II кръг – вдигане от лег – София", date="2014-05-30", loc="София", kind="bench", division="raw")),
    ("s-ekip-2014",            dict(mid="2014-sofia-bp",  division="equipped")),
    ("treti-krag-kraini",      dict(mid="2014-dupnica-3", name="Републиканско първенство 2014 – III кръг – Дупница", date="2014-09-13", loc="Дупница", kind="pl", division="raw")),
    ("1-кръг-г.оряховица",     dict(mid="2015-go-1",      name="ДЛОШ силов трибой 2015 – I кръг – Горна Оряховица", date="2015-04-04", loc="Горна Оряховица", kind="pl", division="raw")),
    ("колев-2015-без",         dict(mid="2015-haskovo-bp",name="ДЛОШ II кръг – Купа „Антон Колев“ 2015 – вдигане от лег – Хасково", date="2015-06-20", loc="Хасково", kind="bench", division="raw")),
    ("колев-2015-екип",        dict(mid="2015-haskovo-bp",division="equipped")),
    ("3-ти-кръг-дупница",      dict(mid="2015-dupnica-3", name="ДЛОШ силов трибой 2015 – III кръг – Дупница", date="2015-09-19", loc="Дупница", kind="pl", division="raw")),
    ("protokol-1-krag-mms",    dict(mid="2016-go-1",      name="ДЛОШ 2016 – I кръг – Горна Оряховица", date="2016-04-02", loc="Горна Оряховица", kind="pl", division="raw")),
    ("2-krag-bez",             dict(mid="2016-haskovo-bp",name="ДЛОШ II кръг – Купа „Антон Колев“ 2016 – вдигане от лег – Хасково", date="2016-06-17", loc="Хасково", kind="bench", division="raw")),
    ("2-krag-s-ekip",          dict(mid="2016-haskovo-bp",division="equipped")),
]
SKIP_FILE = re.compile(r"rekord|рекорд|норматив|^202[5-9]")   # records tables; 2025+ meets are already in the export

def meet_for(fname):
    f = unicodedata.normalize("NFC", fname).lower()
    base = {}
    for key, m in MEETS:
        if key in f:
            full = next(mm for k, mm in MEETS if mm["mid"] == m["mid"] and "name" in mm)
            base = {**full, **m}
            return base
    return None

# ------------------------------------------------------------------ transliteration
LAT2CYR = [("shtch", "щ"), ("sht", "щ"), ("sch", "щ"), ("zh", "ж"), ("dzh", "дж"), ("dj", "дж"), ("ch", "ч"), ("sh", "ш"),
           ("ts", "ц"), ("tz", "ц"), ("kh", "х"), ("yu", "ю"), ("iu", "ю"), ("ya", "я"),
           ("yo", "йо"), ("ye", "йе"), ("ii", "ий"),
           ("a", "а"), ("b", "б"), ("c", "ц"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "и"),
           ("j", "ж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "я"), ("r", "р"),
           ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "в"), ("x", "кс"), ("z", "з")]
VOW = "aeiouy"
def lat_word_to_cyr(w):
    w0 = w.lower(); out = []; i = 0
    while i < len(w0):
        if w0[i] == "y":
            prev = w0[i - 1] if i else ""
            nxt = w0[i + 1] if i + 1 < len(w0) else ""
            if nxt in "aou" and nxt:
                out.append({"a": "я", "u": "ю", "o": "йо"}[nxt]); i += 2; continue
            if nxt == "e": out.append("йе"); i += 2; continue
            if prev and prev in "aeiou": out.append("й")
            elif not nxt: out.append("и")           # Metody -> Методи
            elif not prev: out.append("и")
            else: out.append("ъ")                     # Vylchev -> Вълчев, Petyr -> Петър
            i += 1; continue
        if w0[i] == "j" and i and w0[i - 1] in "aeiou" and (i + 1 == len(w0) or w0[i + 1] not in VOW):
            out.append("й"); i += 1; continue        # Ivajlo -> Ивайло, Projnov -> Пройнов
        if w0[i] == "i" and i and w0[i - 1] in "aeou" and (i + 1 == len(w0) or w0[i + 1] not in VOW):
            out.append("й"); i += 1; continue        # Nikolai, Paliiski handled by "ii"
        if w0.startswith("ia", i) and i + 2 == len(w0):
            out.append("ия"); i += 2; continue       # Maria -> Мария
        for lat, cyr in LAT2CYR:
            if w0.startswith(lat, i):
                out.append(cyr); i += len(lat); break
        else:
            out.append(w0[i]); i += 1
    s = "".join(out)
    return s[:1].upper() + s[1:]

CYR2LAT = {"а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
           "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h",
           "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sht", "ъ": "a", "ь": "y", "ю": "yu", "я": "ya"}
def cyr_to_lat(s):
    out = []
    for w in s.split():
        t = "".join(CYR2LAT.get(c, c) for c in w.lower())
        if w.lower().endswith("ия"): t = t[:-3] + "ia"
        out.append(t[:1].upper() + t[1:])
    return " ".join(out)

def is_latin(s): return bool(re.search(r"[A-Za-z]", s)) and not re.search(r"[А-Яа-я]", s)
def title(s): return " ".join(p[:1].upper() + p[1:].lower() if not p.isupper() or len(p) > 1 else p for p in s.split())

SUR_LAT = re.compile(r"(ov|ev|ova|eva|ski|ska|sky|iev|ieva|ovich|ich)$", re.I)
SUR_CYR = re.compile(r"(ов|ев|ова|ева|ски|ска|иев|иева|ич)$", re.I)
FIRST_FIX = {"Димитар": "Димитър", "Петар": "Петър", "Александар": "Александър", "Александер": "Александър",
             "Силвестар": "Силвестър", "Лачезар": "Лъчезар", "Стиван": "Стивън", "Михайл": "Михаил",
             "Весселин": "Веселин", "Крассимир": "Красимир", "Иванн": "Иван"}
GIVEN = set()
# "a" in Latin is often "ъ" in Bulgarian: Krastev -> Кръстев, Parvanov -> Първанов
ROOTS = [("Краст", "Кръст"), ("Парв", "Първ"), ("Валч", "Вълч"), ("Лачез", "Лъчез"), ("Галаб", "Гълъб"), ("Гард", "Гърд"),
         ("Варбан", "Върбан"), ("Бардар", "Бърдар")]
def fix_roots(c):
    for a_, b_ in ROOTS:
        if c.startswith(a_): return b_ + c[len(a_):]
    return c      # filled from the data: tokens seen as first names next to an -ов/-ев surname

def order(parts, rx, default_swap):
    """Put the given name first. Goodlift lists 'Surname Firstname'; some sheets don't."""
    if len(parts) < 2: return parts
    a, b = rx.search(parts[0]), rx.search(parts[-1])
    if a and not b: return parts[1:] + parts[:1]
    if b and not a: return parts
    ga, gb = parts[0].lower() in GIVEN, parts[-1].lower() in GIVEN
    if gb and not ga: return parts[1:] + parts[:1]
    if ga and not gb: return parts
    return parts[1:] + parts[:1] if default_swap else parts

def std_name(raw):
    """-> (cyrillic 'Име Фамилия', latin 'Firstname Surname') or (None, None) for junk"""
    s = re.sub(r"\s+", " ", str(raw)).strip()
    s = re.sub(r"\s*\(.*?\)", "", s).replace(".", " ").strip(" *")
    s = re.sub(r"\s+", " ", s)
    if len(s.split()) < 2 or re.fullmatch(r"(жени|мъже|women|men)", s.lower()): return None, None
    if is_latin(s):
        cyr_parts = [fix_roots(FIRST_FIX.get(w, w)) for w in (lat_word_to_cyr(p) for p in s.split())]
        # decide order on the Cyrillic tokens (given-name list is Cyrillic), apply to both
        swapped = order(cyr_parts, SUR_CYR, True) != cyr_parts
        lat_parts = [p[:1].upper() + p[1:].lower() for p in s.split()]
        if swapped: cyr_parts, lat_parts = cyr_parts[1:] + cyr_parts[:1], lat_parts[1:] + lat_parts[:1]
        cyr = ALIASES.get(" ".join(cyr_parts), " ".join(cyr_parts))
        return cyr, " ".join(lat_parts)
    cyr = " ".join(FIRST_FIX.get(w, w) for w in order(title(s).split(), SUR_CYR, False))
    cyr = ALIASES.get(cyr, cyr)
    return cyr, cyr_to_lat(cyr)

# obvious typos of the same lifter across protocols
ALIASES = {"Добромир Куиюмирджиев": "Добромир Куюмджиев", "Добромир Кюмурджиев": "Добромир Куюмджиев",
           "Станислав Щиков": "Станислав Щирков", "Здравко Сарафимов": "Здравко Серафимов",
           "Светлозар Янев": "Светозар Янев", "Райко Ранов": "Райко Райнов", "Владимир Вулчев": "Владимир Вълчев",
           "Стивен Гаров": "Стивън Гаров", "Салим Себахтим": "Себахтин Салим", "Салим Себахтин": "Себахтин Салим", "Себахтим Салим": "Себахтин Салим", "Борисав Цветанов": "Борислав Цветанов",
           "Мишел Мартин": "Мишел Мартин", "Юлиа Герасимова": "Юлия Герасимова", "Снежана Ангелова": "Снежана Ангелова"}

# ------------------------------------------------------------------ clubs
CLUBS = {
    "Локомотив София":      ["loko-sf", "loko sf", "lokomotivsofia", "локо сф", "локо-сф", "локомотив софия"],
    "Локомотив Олимп ГО":   ["loko-go", "loko go", "loko olymp", "lokomotiv olimp", "локо го", "локо-го", "локо гo", "локомотив-олимп",
                             "локомотив олимп", "локомотив олимп го", "локо г.оряховица", "локо-олимп", "lokomotiv go", "loko gorna oryahovitsa"],
    "Олимпия Морава":       ["morava", "olimpia morava", "olymp-mora", "olympia", "олимпия", "о.морава", "морава", "олимпия морава"],
    "Марек":                ["marek 13", "mar.13", "marek", "marek13", "marek-13", "марек", "марек 13", "марек13"],
    "Картел":               ["kartel", "kartel sport", "картел"],
    "ПВЛ":                  ["pvl", "pvl team", "пвл"],
    "НСА":                  ["nsa", "нса", "national sports academy"],
    "Цунами":               ["tsunami", "цунами"],
    "Атлас":                ["atlas", "atlas t", "атлас", "атлас тунджа"],
    "Максимус":             ["maximus", "maksimus", "maksimus-k", "максимус", "максимус аец"],
    "99 Пловдив":           ["99", "99 plovdiv"],
    "Красота и сила":       ["krasota", "krasota i sila", "красота", "красота и сила"],
    "Бяла мечка":           ["b.mechka", "bjala mech", "bjala mechka", "byala mechka"],
    "Боди Релакс":          ["body", "b.relax", "body relax", "bodi relax", "bodi relax 2003"],
    "Дарк Билд":            ["dark", "d.bild", "dark build", "dark bild"],
    "Чавдар":               ["chavdar"],
    "Пауър Джим":           ["power-gym", "power gym", "power gim", "p.jim", "pouer jim"],
    "Олимп Созопол":        ["olimp-soz.", "olimp - sozopol", "созопол"],
    "Гладиатор":            ["gladiator"],
    "Дориан":               ["dorian", "dorian - sliven"],
    "Херкулес":             ["hrk", "hercules", "hercules i", "herkules", "херкулес"],
    "Аякс":                 ["ayax", "ayaks", "аякс", "аякс хасково"],
    "Аполон":               ["apolon"],
    "Флекс":                ["flex", "флекс", "флекс разград"],
    "Индивидуален":         ["ind.", "ind", "individualno", "инд.", "инд"],
    "МНГ":                  ["mng", "мнг", "ем ен джи"],
    "Стренгт Скуад":        ["s sq", "s str", "strength squad", "stregnth squad", "стренгт скуад", "стренг скуад", "скуад"],
    "Стронг":               ["stron", "strong", "стронг"],
    "Юнак Кърджали":        ["yunak kardzhali", "юнак кърджали"],
    "Юнак":                 ["yunak", "юнак"],
    "ЦСКА-89":              ["cska-89", "цска", "скст цска-89"],
    "Пауър Дедлифт":        ["power deadlift", "пауър деадлифт", "паур деадлифт", "п.дедлифт", "дедлифт", "пауър дедлифт"],
    "Сила Тунджа":          ["sila tundja", "sila tundzha"],
    "Джим Добрич":          ["gym-dobrich"],
    "Пантер":               ["panter"],
    "Гаврил Радомир":       ["gr", "гаврил", "гаврил радомир"],
}
CLUB_MAP = {v: k for k, vs in CLUBS.items() for v in vs}
def std_club(raw):
    if isinstance(raw, float) and raw.is_integer(): raw = int(raw)
    s = re.sub(r"\s+", " ", str(raw or "")).strip()
    if not s or s.lower() in ("izvynkl.", "—", "-", "bulgaria", "wrpf belarus"): return ""
    return CLUB_MAP.get(s.lower(), CLUB_MAP.get(s.lower().rstrip("."), s))

# ------------------------------------------------------------------ formulas
def _poly(c, x): return sum(ci * x ** i for i, ci in enumerate(c))
WILKS = {"M": [-216.0475144, 16.2606339, -0.002388645, -0.00113732, 7.01863e-06, -1.291e-08],
         "F": [594.31747775582, -27.23842536447, 0.82112226871, -0.00930733913, 4.731582e-05, -9.054e-08]}
DOTS = {"M": [-307.75076, 24.0900756, -0.1918759221, 0.0007391293, -0.000001093],
        "F": [-57.96288, 13.6175032, -0.1126655495, 0.0005158568, -0.0000010706]}
def wilks(g, bw, t):
    if not bw or not t: return 0
    bw = min(max(bw, 40 if g == "M" else 26.51), 201.9 if g == "M" else 154.53)
    return round(t * 500 / _poly(WILKS[g], bw), 2)
def dots(g, bw, t):
    if not bw or not t: return 0
    bw = min(max(bw, 40), 210 if g == "M" else 150)
    return round(t * 500 / _poly(DOTS[g], bw), 2)
IPF = {"M": [53, 59, 66, 74, 83, 93, 105, 120], "F": [43, 47, 52, 57, 63, 69, 76, 84]}
def ipf_class(g, bw):
    for c in IPF[g]:
        if bw <= c: return c
    return IPF[g][-1]

# ------------------------------------------------------------------ readers (value, struck-out)
def rows_xls(path):
    import xlrd
    wb = xlrd.open_workbook(path, formatting_info=True)
    for sh in wb.sheets():
        merged = {}
        for r0, r1, c0, c1 in sh.merged_cells:      # header groups like "All Squat" span 4 columns
            for r in range(r0, r1):
                for c in range(c0, c1): merged[(r, c)] = sh.cell_value(r0, c0)
        rows = []
        for r in range(sh.nrows):
            vals, st = [], []
            for c in range(sh.ncols):
                v = merged.get((r, c), sh.cell_value(r, c))
                vals.append(None if v == "" else v)
                try: st.append(bool(wb.font_list[wb.xf_list[sh.cell_xf_index(r, c)].font_index].struck_out))
                except Exception: st.append(False)
            rows.append((vals, st))
        yield sh.name, rows

def rows_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    for ws in wb.worksheets:
        merged = {}
        for rg in ws.merged_cells.ranges:
            v = ws.cell(rg.min_row, rg.min_col).value
            for r in range(rg.min_row, rg.max_row + 1):
                for c in range(rg.min_col, rg.max_col + 1): merged[(r, c)] = v
        rows = []
        for r, row in enumerate(ws.iter_rows(), 1):
            rows.append(([merged.get((r, c), cell.value) for c, cell in enumerate(row, 1)],
                         [bool(cell.font and cell.font.strike) for cell in row]))
        yield ws.title, rows

def rows_ods(path):
    import pandas as pd
    for name, df in pd.read_excel(path, engine="odf", header=None, sheet_name=None).items():
        yield name, [([None if (isinstance(v, float) and v != v) else v for v in r], [False] * len(r))
                     for r in df.itertuples(index=False)]

def low(v): return re.sub(r"\s+", " ", str(v if v is not None else "")).strip().lower()
def uniq(vals): return list(dict.fromkeys(low(v) for v in vals if low(v)))

def att(v, struck=False):
    """-> (weight|None, fail)"""
    if v is None: return None, False
    if isinstance(v, (int, float)):
        return (abs(float(v)), v < 0 or struck) if v else (None, False)
    s = low(v).replace(",", ".")
    if s in ("", "#", "-", "—", "–"): return None, False
    fail = struck or bool(re.search(r"[xх]", s)) or s.startswith("-")
    m = re.search(r"\d+(\.\d+)?", s)
    if not m: return (0.0, True) if fail else (None, False)
    return float(m.group()), fail

def numv(v):
    w, f = att(v)
    return w

# ------------------------------------------------------------------ section rows
def section(vals):
    """Return dict(wc=?, gender=?, age=?) for section/heading rows, else None."""
    u = uniq(vals)
    if not u or len(u) > 2: return None
    t = " ".join(u)
    out = {}
    if len(t) <= 25 and not re.search(r"жени.*мъже|мъже.*жени|младежи и девойки", t):   # not titles
        if re.search(r"\bжени\b|women|девойки", t): out["gender"] = "F"
        elif re.search(r"\bмъже\b|\bmen\b|юноши|младежи", t): out["gender"] = "M"
    m = re.search(r"(?:^|\s|-|до|кат\.?)\s*(\d{2,3}(?:[.,]5)?)\s*(\+)?\s*(?:kg|кг)|над\s*(\d{2,3})|(\d{2,3})\s*\+|\+\s*(\d{2,3})", t)
    if m:
        out["wc"] = float((m.group(1) or m.group(3) or m.group(4) or m.group(5)).replace(",", "."))
        out["plus"] = bool(m.group(2) or m.group(3) or m.group(4) or m.group(5))
    if re.search(r"subjunior|junior|open|masters", t): out["age"] = t
    return out or None

# ------------------------------------------------------------------ layout parsers
def rec(name, club, bw, born, lifts, total, extra=None):
    return dict(name=name, club=club, bw=bw, born=born, lifts=lifts, total=total, **(extra or {}))

def gl_header(vals):
    lab = [low(v) for v in vals]
    if not lab or lab[0] != "pl." or not any(x in ("lifters", "name") for x in lab): return None
    cols = {"lifts": {}}
    i = 0
    while i < len(lab):
        l = lab[i]; j = i
        while j + 1 < len(lab) and lab[j + 1] == l: j += 1
        run = list(range(i, j + 1))
        lift = "squat" if "squat" in l else "bench" if "bench" in l else "deadlift" if "dead" in l else None
        if lift and len(run) >= 3: cols["lifts"][lift] = ("att", run[:3])
        elif lift and len(run) == 2: cols["lifts"][lift] = ("best", run[0])
        elif l in ("lifters", "name"): cols["name"] = i
        elif l in ("by", "b.date"): cols["born"] = i
        elif l == "nation": cols["club"] = i
        elif l == "weight": cols["bw"] = i
        elif l == "total": cols["total"] = i
        elif re.fullmatch(r"1 att\.?", l): cols["lifts"]["bench"] = ("att", [i, i + 1, i + 2]); j = i + 2
        elif l == "result" and "bench_best" not in cols: cols["bench_best"] = i
        i = j + 1
    return cols if "name" in cols and cols["lifts"] else None

def parse_gl(sheets, meta):
    out = []
    last = next((h for _, rows in sheets for v, _ in rows if (h := gl_header(v))), None)  # sheets without their own header
    for sn, rows in sheets:
        s = low(sn)
        if "уилкс" in s or "wilks" in s: continue
        gender = meta.get("gender") or ("F" if re.search(r"жени|women", s) and "мъже" not in s else
                                        "M" if re.search(r"мъже|men", s) and "жени" not in s else None)
        cols, wc, plus = None, None, False
        started = stop = False
        for vals, st in rows:
            h = gl_header(vals)
            if h: cols = last = h; stop = False; continue
            u = uniq(vals)
            if not u: continue
            if any(re.match(r"best lifters|nation \(|abbreviations|клуб \(|отборно|абсолютно|общо крайно", x) for x in u):
                stop = True; continue   # summary tables after the protocol
            if not started and any(x in ("detailed scoresheet", "scoresheet") for x in u):
                started = True
            sec = section(vals)
            name_cell = vals[1] if len(vals) > 1 else None
            is_data = re.fullmatch(r"\d+(\.0)?\.?|-|dq", low(vals[0])) and isinstance(name_cell, str) and re.search(r"[A-Za-zА-Яа-я]{2}", name_cell)
            if stop and any(re.match(r"(sub-?juniors?|juniors?|seniors?|masters?|open)\b|-\s*\d+(\.5)?\s*kg|\d+\+\s*kg", x) for x in u) and not is_data:
                stop = False        # new age block after a summary table (NSA-style export)
            if sec and not is_data:
                if "gender" in sec and not meta.get("gender"): gender = sec["gender"]
                if "wc" in sec: wc, plus = sec["wc"], sec["plus"]
                continue
            if not is_data or stop: continue
            c = cols or last
            if not c: continue
            g = lambda k: vals[c[k]] if k in c and c[k] < len(vals) else None
            lifts = {}
            for lift, (typ, idx) in c["lifts"].items():
                if typ == "att":
                    a = [att(vals[k], st[k]) if k < len(vals) else (None, False) for k in idx]
                    lifts[lift] = (a, None)
                else:
                    lifts[lift] = ([(None, False)] * 3, numv(vals[idx]))
            if "bench_best" in c and "bench" in lifts:
                lifts["bench"] = (lifts["bench"][0], numv(vals[c["bench_best"]]))
            tot = g("total")
            out.append(rec(name_cell, g("club"), numv(g("bw")), g("born"), lifts,
                           0.0 if low(tot) in ("out", "disq.", "dq") else numv(tot),
                           dict(gender=gender, wc=wc, plus=plus)))
    return out

def parse_cyr2014(sheets, meta):
    out = []
    for sn, rows in sheets:
        if low(sn) != "sheet1": continue               # Sheet2 = squat-only copy
        top = [low(v) for v in rows[0][0]]
        lift_cols = {}
        for lift, word in (("squat", "клек"), ("bench", "лег"), ("deadlift", "тяга")):
            idx = [i for i, t in enumerate(top) if t == word]
            if idx: lift_cols[lift] = (idx[:3], idx[2] + 1)
        tot_c = next(i for i, t in enumerate(top) if "трибой" in t)
        gender, wc, plus = None, None, False
        for vals, st in rows[1:]:
            u = uniq(vals)
            if not u: continue
            if re.search(r"отборно", " ".join(u)): break
            sec = section(vals)
            name = vals[1] if len(vals) > 1 else None
            if sec and not (isinstance(name, str) and any(numv(v) for v in vals[3:6])):
                gender = sec.get("gender", gender)
                if "wc" in sec: wc, plus = sec["wc"], sec["plus"]
                continue
            if not (isinstance(name, str) and re.search(r"[А-Яа-я]{2}", name)): continue
            lifts = {}
            for lift, (ai, bi) in lift_cols.items():
                a = [att(vals[k], st[k]) for k in ai]
                lifts[lift] = (a, numv(vals[bi]))
            if not any(w for l in lifts.values() for w, _ in l[0]): continue
            out.append(rec(name, vals[2], None, None, lifts, numv(vals[tot_c]), dict(gender=gender, wc=wc, plus=plus)))
    return out

def parse_ods(sheets, meta):
    out = []
    for sn, rows in sheets:
        hdr = None; gender = None; wc = None; plus = False
        for vals, st in rows:
            lab = [low(v) for v in vals]
            if "име и фамилия" in lab:
                hdr = {"name": lab.index("име и фамилия"), "club": lab.index("клуб"), "bw": lab.index("лично тегло"),
                       "total": lab.index("тотал") if "тотал" in lab else None}
                ones = [i for i, t in enumerate(lab) if t == "1"]
                hdr["lifts"] = {l: ([i, i + 1, i + 2], i + 3) for l, i in zip(("squat", "bench", "deadlift"), ones)}
                continue
            cat = next((low(v) for v in vals if v is not None and low(v).startswith("категория")), None)
            if cat:
                gender = "F" if "жени" in cat else "M" if "мъже" in cat else gender
                m = re.search(r"(\d{2,3})\s*кг", cat); wc = float(m.group(1)); plus = "над" in cat
                continue
            if re.search(r"отборно класиране", " ".join(lab)): break
            if not hdr: continue
            name = vals[hdr["name"]]
            if not (isinstance(name, str) and re.search(r"[А-Яа-я]{2}", name)): continue
            lifts = {}
            for l, (ai, bi) in hdr["lifts"].items():
                best = numv(vals[bi])
                a = [att(vals[k]) for k in ai]
                # no formatting in this file: infer misses from the lift result
                fixed, seen_best = [], False
                for k in range(2, -1, -1):
                    w, f = a[k]
                    if w is None: fixed.append((w, f)); continue
                    if best is None: fixed.append((w, True))
                    elif w > best: fixed.append((w, True))
                    elif w == best: fixed.append((w, seen_best)); seen_best = True
                    else: fixed.append((w, False))
                lifts[l] = (fixed[::-1], best)
            out.append(rec(name, vals[hdr["club"]], numv(vals[hdr["bw"]]), None, lifts,
                           numv(vals[hdr["total"]]) if hdr["total"] is not None else None,
                           dict(gender=gender, wc=wc, plus=plus)))
    return out

def parse_file(path, meta):
    ext = path.lower().rsplit(".", 1)[-1]
    reader = {"xls": rows_xls, "xlsx": rows_xlsx, "ods": rows_ods}[ext]
    sheets = list(reader(path))
    if ext == "ods": return parse_ods(sheets, meta), "ODS"
    if any(gl_header(v) for _, rows in sheets for v, _ in rows[:12]): return parse_gl(sheets, meta), "GL"
    if any(low(v) == "клек" for _, rows in sheets[:1] for v in rows[0][0]): return parse_cyr2014(sheets, meta), "CYR"
    return [], "?"

# ------------------------------------------------------------------ build
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def hid(*p): return "imp-" + hashlib.sha1("|".join(p).encode()).hexdigest()[:12]
def rid(): return f"{int(time.time()*1000)}-" + "".join(random.choices(string.ascii_lowercase + string.digits, k=9))
def nkey(s): return "".join(sorted(re.sub(r"[^а-яa-z ]", "", s.lower().replace("ё", "е")).split()))
def pkey(k):
    k = k.replace("ъ", "а").replace("й", "и").replace("ьо", "йо").replace("ю", "у").replace("я", "а")
    return re.sub(r"(.)\1+", r"\1", k)
EMPTY = lambda: {"attempt1": {"weight": 0, "result": ""}, "attempt2": {"weight": 0, "result": ""},
                 "attempt3": {"weight": 0, "result": ""}, "best": 0}
F_SET, M_SET = {43, 44, 47, 48, 52, 57, 63, 69, 72, 76, 84}, {59, 66, 74, 83, 93, 105, 120}

def gender_from_name(cyr):
    sur = cyr.split()[-1].lower() if cyr.split() else ""
    first = cyr.split()[0].lower() if cyr.split() else ""
    if re.search(r"(ова|ева|ска|ина|на)$", sur): return "F"
    if re.search(r"(ов|ев|ски|ин|ян)$", sur): return "M"
    if first.endswith(("а", "я")): return "F"
    return None

def lift_obj(atts, best):
    o = EMPTY()
    for i, (w, f) in enumerate(atts[:3]):
        if w is not None: o[f"attempt{i+1}"] = {"weight": float(w), "result": "fail" if f else "good"}
    goods = [w for w, f in atts if w is not None and not f]
    o["best"] = float(best if best is not None else (max(goods) if goods else 0))
    if not goods and best is None: o["best"] = 0.0
    return o

def born_year(v, meet_year):
    if v is None: return ""
    if isinstance(v, (int, float)): y = int(v)
    else:
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", str(v))
        if m:
            y = int(m.group(3)); y = y + (1900 if y > 30 else 2000) if y < 100 else y
        else:
            m = re.search(r"(19|20)\d\d", str(v)); y = int(m.group()) if m else 0
    return str(y) if 1935 <= y <= meet_year - 12 else ""

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="bpl_files")
    ap.add_argument("--merge")
    ap.add_argument("-o", "--out", default="bpl_results.json")
    ap.add_argument("--no-club-cleanup", action="store_true", help="do not rename clubs of athletes already in --merge")
    a = ap.parse_args()

    data = {"version": 1, "exportDate": now(), "athletes": [], "meets": [], "results": []}
    if a.merge: data = json.load(open(a.merge, encoding="utf-8"))
    data["exportDate"] = now()
    if not a.no_club_cleanup:
        for ath in data["athletes"]: ath["club"] = std_club(ath["club"])
    by_key = {nkey(x["name"]): x for x in data["athletes"]}
    report, merges = [], set()
    per_meet = {}

    for f in sorted(os.listdir(a.dir)):
        fn = unicodedata.normalize("NFC", f)
        if f.startswith(".") or not fn.lower().endswith((".xls", ".xlsx", ".ods")): continue
        if SKIP_FILE.search(fn.lower()): report.append((fn, "skipped")); continue
        meta = meet_for(fn)
        if not meta: report.append((fn, "no meet info – skipped")); continue
        try:
            recs, layout = parse_file(os.path.join(a.dir, f), meta)
        except Exception as e:
            report.append((fn, f"ERROR {type(e).__name__}: {e}")); continue
        report.append((fn, f"{layout}: {len(recs)} rows"))
        per_meet.setdefault(meta["mid"], (meta, []))[1].extend((r, meta) for r in recs)

    # learn given names: existing athletes + tokens standing next to an -ов/-ев surname
    for x in data["athletes"]:
        if x["name"].split(): GIVEN.add(x["name"].split()[0].lower())
    for _, items in per_meet.values():
        for r, _m in items:
            toks = re.sub(r"[.\s]+", " ", str(r["name"])).strip().split()
            toks = [lat_word_to_cyr(t) if is_latin(t) else t for t in toks]
            if len(toks) == 2:
                a_, b_ = SUR_CYR.search(toks[0]), SUR_CYR.search(toks[1])
                if a_ and not b_: GIVEN.add(FIRST_FIX.get(toks[1].title(), toks[1].title()).lower())
                if b_ and not a_: GIVEN.add(FIRST_FIX.get(toks[0].title(), toks[0].title()).lower())

    for mid, (meta, items) in per_meet.items():
        meet = {"id": hid("meet", mid), "name": meta["name"], "date": meta["date"], "location": meta["loc"],
                "federation": "БФСТ", "createdAt": now()}
        data["meets"] = [m for m in data["meets"] if m["id"] != meet["id"]] + [meet]
        data["results"] = [r for r in data["results"] if r["meetId"] != meet["id"]]
        year = int(meta["date"][:4]); seen = set()
        for r, fmeta in items:
            cyr, lat = std_name(r["name"])
            if not cyr or len(nkey(cyr)) < 4: continue
            wc = r.get("wc")
            g = fmeta.get("gender") or gender_from_name(cyr) or r.get("gender") or \
                ("F" if wc in F_SET else "M" if wc in M_SET else "M")
            k = nkey(cyr)
            ath = by_key.get(k)
            if ath is None:     # transliteration variants of the same person (Petar/Petyr, Tzekov/Tsekov ...)
                pk = pkey(k)
                cand = [x for kk, x in by_key.items() if pkey(kk) == pk and x["gender"] == g]
                if cand:
                    ath = cand[0]
                    if nkey(ath["name"]) != k: merges.add((cyr, ath["name"]))
            if ath is not None:   # don't attach an old result to a namesake who wasn't born yet
                try: by0 = int(ath.get("birthdate") or 0)
                except ValueError: by0 = 0
                if 1935 <= by0 and year - by0 < 10:
                    k = k + "|old"; ath = by_key.get(k)
            club = std_club(r["club"])
            if ath is None:
                ath = {"id": hid("ath", k), "name": cyr, "nameLatin": lat, "gender": g, "weightClass": 0,
                       "division": "open", "club": club, "birthdate": "", "createdAt": now()}
                data["athletes"].append(ath); by_key[k] = ath
            if (mid, ath["id"]) in seen: continue            # same lifter listed in open + age sheets
            seen.add((mid, ath["id"]))
            if not ath.get("nameLatin"): ath["nameLatin"] = lat
            if club and (not ath.get("club")): ath["club"] = club
            by = born_year(r.get("born"), year)
            if by and not ath.get("birthdate"): ath["birthdate"] = by
            bw = r["bw"] or 0.0
            if wc:
                if g == "F" and wc == 62: wc = 63          # typo in the 2015 protocol ("до 62кг, жени")
                wc = int(wc) if float(wc).is_integer() else wc
            elif bw:
                wc = ipf_class(g, bw)
            else:
                wc = 0
            if not ath.get("weightClass"): ath["weightClass"] = wc
            L = r["lifts"]; bench_only = meta["kind"] == "bench"
            sq = lift_obj(*L["squat"]) if "squat" in L and not bench_only else EMPTY()
            bp = lift_obj(*L["bench"]) if "bench" in L else EMPTY()
            dl = lift_obj(*L["deadlift"]) if "deadlift" in L and not bench_only else EMPTY()
            if bench_only:
                total = bp["best"]
            else:
                bests = [sq["best"], bp["best"], dl["best"]]
                total = r["total"] if r["total"] is not None else (sum(bests) if all(bests) else 0.0)
                if not all(bests): total = 0.0
            notes = []
            if bench_only: notes.append("bench only")
            chk = [bp] if bench_only else [sq, bp, dl]
            incons = any(max([x[f"attempt{i}"]["weight"] for i in (1, 2, 3) if x[f"attempt{i}"]["result"] == "good"] or [x["best"]]) != x["best"] for x in chk)
            if not bench_only and total and abs(sq["best"] + bp["best"] + dl["best"] - total) > 0.01: incons = True
            if incons: notes.append("несъответствие в протокола (опити/резултат/тотал)")
            if meta.get("best_only"): notes.append("само крайни резултати (без опити)")
            if low(r["club"]) == "izvynkl.": notes.append("извън класиране")
            if not bw: notes.append("няма собствено тегло в протокола")
            data["results"].append({
                "id": rid(), "athleteId": ath["id"], "meetId": meet["id"], "division": fmeta["division"],
                "weightClass": wc, "bodyweight": float(bw), "squat": sq, "bench": bp, "deadlift": dl,
                "total": float(total), "wilks": wilks(ath["gender"], bw, total), "dots": dots(ath["gender"], bw, total),
                "notes": "; ".join(notes), "createdAt": now()})

    json.dump(data, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    for fn, msg in report: print(f"  {msg:<22} {fn}")
    if merges:
        print("\nName variants merged:"); [print(f"  {x}  ->  {y}") for x, y in sorted(merges)]
    print(f"\n{len(data['athletes'])} athletes, {len(data['meets'])} meets, {len(data['results'])} results -> {a.out}")

if __name__ == "__main__":
    main()
