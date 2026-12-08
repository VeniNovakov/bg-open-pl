"""Club pages, computed from the store. A lifter's current club comes from their latest result
that names a club, or from a later move made by a club owner; every other club they lifted for
lists them as a former member. Merges and moves are an Overlay: the results are never changed."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from ..models import Lifter, LifterStatus
from .store import MeetRecord, Store

TOP_LIFTERS = 5


def club_key(name: str) -> str:
    return " ".join(name.split()).casefold()


@dataclass(frozen=True)
class Move:
    person: tuple[str, str]
    club: str
    when: date


@dataclass(frozen=True)
class Overlay:
    """What club owners changed. Empty when there are no accounts."""

    aliases: dict[str, str] = field(default_factory=dict)  # club_key of a spelling -> club name
    moves: tuple[Move, ...] = ()
    created: tuple[str, ...] = ()  # clubs added on the site, which may have no results

    def name_of(self, spelling: str) -> str:
        return self.aliases.get(club_key(spelling), spelling)

    def key_of(self, spelling: str) -> str:
        return club_key(self.name_of(spelling))


NO_CHANGES = Overlay()


def person_key(sex: str | None, name: str) -> tuple[str, str]:
    return ({"U": "?", None: "?"}.get(sex, sex), name.casefold().strip())


def _person(lifter: Lifter) -> tuple[str, str]:
    return person_key(lifter.sex, lifter.name)


def _when(rec: MeetRecord) -> tuple[bool, str]:
    return (rec.meet.date is not None, rec.slug)  # undated meets count as the oldest


def _rows(store: Store) -> list[tuple[MeetRecord, Lifter]]:
    """Every result that names a club, oldest first."""
    return [(rec, x) for rec in sorted(store.meets.values(), key=_when)
            for x in rec.lifters if club_key(x.club)]


def current_clubs(store: Store, overlay: Overlay = NO_CHANGES) -> dict[tuple[str, str], str]:
    """Lifter -> key of their current club."""
    latest = {_person(x): (rec.meet.date or date.min, overlay.key_of(x.club))
              for rec, x in _rows(store)}
    for move in sorted(overlay.moves, key=lambda m: m.when):
        # A newer result beats an older move; on the same day the move counts.
        if move.person in latest and move.when >= latest[move.person][0]:
            latest[move.person] = (move.when, overlay.key_of(move.club))
    return {person: key for person, (_, key) in latest.items()}


def _display_name(key: str, rows: list[tuple[MeetRecord, Lifter]], overlay: Overlay) -> str:
    for name in (*overlay.aliases.values(), *overlay.created):
        if club_key(name) == key:
            return name
    return Counter(" ".join(x.club.split()) for _, x in rows).most_common(1)[0][0]


def _by_club(store: Store, overlay: Overlay) -> dict[str, list[tuple[MeetRecord, Lifter]]]:
    out: dict[str, list[tuple[MeetRecord, Lifter]]] = {
        overlay.key_of(name): [] for name in overlay.created}
    for rec, x in _rows(store):
        out.setdefault(overlay.key_of(x.club), []).append((rec, x))
    return out


def list_clubs(store: Store, overlay: Overlay = NO_CHANGES) -> list[dict]:
    current = current_clubs(store, overlay)
    members = Counter(current.values())
    out = []
    for key, mine in _by_club(store, overlay).items():
        people = {_person(x) for _, x in mine} | {p for p, club in current.items() if club == key}
        out.append({"name": _display_name(key, mine, overlay), "members": members[key],
                    "lifters": len(people), "meets": len({rec.slug for rec, _ in mine}),
                    "last_meet": mine[-1][0].slug if mine else None})
    return sorted(out, key=lambda c: (-c["members"], -c["lifters"], c["name"].casefold()))


def club_detail(store: Store, name: str, overlay: Overlay = NO_CHANGES) -> dict | None:
    key = overlay.key_of(name)
    clubs = _by_club(store, overlay)
    current = current_clubs(store, overlay)
    joined = {p for p, club in current.items() if club == key}
    if key not in clubs and not joined:
        return None
    mine = clubs.get(key, [])

    people: dict[tuple[str, str], dict] = {}
    for rec, x in mine:  # oldest first, so name and last_meet end up the newest
        m = people.setdefault(_person(x), {"results": 0, "best_points": None})
        m.update(name=x.name, sex=x.sex, last_meet=rec.slug,
                 current=current[_person(x)] == key)
        m["results"] += 1
        if x.status is LifterStatus.RANKED and x.points is not None:
            m["best_points"] = max(m["best_points"] or 0, float(x.points))
    for _, x in _rows(store):  # moved here, no result for this club yet
        if _person(x) in joined and (_person(x) not in people
                                     or people[_person(x)]["results"] == 0):
            people[_person(x)] = {"results": 0, "best_points": None, "name": x.name,
                                  "sex": x.sex, "last_meet": None, "current": True}

    best: dict[tuple[str, str], dict[tuple[str, str], tuple[MeetRecord, Lifter]]] = {}
    for rec, x in mine:
        if (x.status is not LifterStatus.RANKED or x.points is None or x.event != "SBD"
                or x.sex not in ("F", "M")):
            continue
        group = best.setdefault((x.sex, x.equipment), {})
        if _person(x) not in group or x.points > group[_person(x)][1].points:
            group[_person(x)] = (rec, x)

    return {
        "name": _display_name(key, mine, overlay),
        "also": sorted({" ".join(x.club.split()) for _, x in mine if club_key(x.club) != key}),
        "members": sorted(people.values(), key=lambda m: m["name"].casefold()),
        "meets": [{"slug": slug, "lifters": n} for slug, n in
                  reversed(Counter(rec.slug for rec, _ in mine).items())],
        "best": [{"sex": sex, "equipment": equipment,
                  "rows": sorted(group.values(),
                                 key=lambda t: (-t[1].points, t[1].name))[:TOP_LIFTERS]}
                 for (sex, equipment), group in sorted(best.items())],
    }
