"""Club pages, computed from the store. A lifter's current club is the one on their latest
result that names a club; every other club they lifted for lists them as a former member."""

from __future__ import annotations

from collections import Counter

from ..models import Lifter, LifterStatus
from .store import MeetRecord, Store

TOP_LIFTERS = 5


def club_key(name: str) -> str:
    return " ".join(name.split()).casefold()


def _person(lifter: Lifter) -> tuple[str, str]:
    return (lifter.sex or "?", lifter.name.casefold().strip())


def _when(rec: MeetRecord) -> tuple[bool, str]:
    return (rec.meet.date is not None, rec.slug)  # undated meets count as the oldest


def _rows(store: Store) -> list[tuple[MeetRecord, Lifter]]:
    """Every result that names a club, oldest first."""
    return [(rec, x) for rec in sorted(store.meets.values(), key=_when)
            for x in rec.lifters if club_key(x.club)]


def _current(rows: list[tuple[MeetRecord, Lifter]]) -> dict[tuple[str, str], str]:
    return {_person(x): club_key(x.club) for _, x in rows}


def _display_name(rows: list[tuple[MeetRecord, Lifter]]) -> str:
    return Counter(" ".join(x.club.split()) for _, x in rows).most_common(1)[0][0]


def list_clubs(store: Store) -> list[dict]:
    rows = _rows(store)
    by_club: dict[str, list[tuple[MeetRecord, Lifter]]] = {}
    for rec, x in rows:
        by_club.setdefault(club_key(x.club), []).append((rec, x))
    members = Counter(_current(rows).values())
    out = [{"name": _display_name(mine), "members": members[key],
            "lifters": len({_person(x) for _, x in mine}),
            "meets": len({rec.slug for rec, _ in mine}), "last_meet": mine[-1][0].slug}
           for key, mine in by_club.items()]
    return sorted(out, key=lambda c: (-c["members"], -c["lifters"], c["name"].casefold()))


def club_detail(store: Store, name: str) -> dict | None:
    rows = _rows(store)
    key = club_key(name)
    mine = [(rec, x) for rec, x in rows if club_key(x.club) == key]
    if not mine:
        return None
    current = _current(rows)

    people: dict[tuple[str, str], dict] = {}
    for rec, x in mine:  # oldest first, so name and last_meet end up the newest
        m = people.setdefault(_person(x), {"results": 0, "best_points": None})
        m.update(name=x.name, sex=x.sex, last_meet=rec.slug,
                 current=current[_person(x)] == key)
        m["results"] += 1
        if x.status is LifterStatus.RANKED and x.points is not None:
            m["best_points"] = max(m["best_points"] or 0, float(x.points))

    best: dict[tuple[str, str], dict[tuple[str, str], tuple[MeetRecord, Lifter]]] = {}
    for rec, x in mine:
        if (x.status is not LifterStatus.RANKED or x.points is None or x.event != "SBD"
                or x.sex not in ("F", "M")):
            continue
        group = best.setdefault((x.sex, x.equipment), {})
        if _person(x) not in group or x.points > group[_person(x)][1].points:
            group[_person(x)] = (rec, x)

    return {
        "name": _display_name(mine),
        "members": sorted(people.values(), key=lambda m: m["name"].casefold()),
        "meets": [{"slug": slug, "lifters": n} for slug, n in
                  reversed(Counter(rec.slug for rec, _ in mine).items())],
        "best": [{"sex": sex, "equipment": equipment,
                  "rows": sorted(group.values(),
                                 key=lambda t: (-t[1].points, t[1].name))[:TOP_LIFTERS]}
                 for (sex, equipment), group in sorted(best.items())],
    }
