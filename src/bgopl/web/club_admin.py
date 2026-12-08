"""Club owners. An admin makes someone an owner of a club; owners merge their clubs, move
lifters and ask for new clubs. Everything is stored beside the results and can be undone."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import Engine, delete, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session as Db

from ..db.models import (
    AuditEntry,
    ClaimedLifter,
    Club,
    ClubAlias,
    ClubMove,
    ClubOwner,
    ClubRequest,
    User,
)
from .claims import DecisionIn, LifterIn, guards, lifter_row
from .clubs import (
    NO_CHANGES,
    Move,
    Overlay,
    club_detail,
    club_key,
    current_clubs,
    list_clubs,
    person_key,
)
from .deps import get_store
from .store import Store


class NameIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class MergeIn(BaseModel):
    keep: str
    absorb: str


class MoveIn(LifterIn):
    to: str
    moved_on: date


def load_overlay(engine: Engine) -> Overlay:
    with Db(engine) as db:
        clubs = {c.id: c for c in db.scalars(select(Club))}
        aliases = {a.name_key: clubs[a.club_id].name for a in db.scalars(select(ClubAlias))}
        moves = db.execute(
            select(ClubMove, ClaimedLifter).join(ClaimedLifter,
                                                 ClaimedLifter.id == ClubMove.lifter_id)
            .where(ClubMove.status == "approved").order_by(ClubMove.id)).all()
        return Overlay(
            aliases=aliases,
            moves=tuple(Move(person_key(who.sex, who.name), clubs[m.to_club_id].name, m.moved_on)
                        for m, who in moves),
            created=tuple(c.name for c in clubs.values() if c.added_on_site))


def _public_overlay(engine: Engine) -> Overlay:
    """For the public club pages, which must work even when the database does not."""
    try:
        return load_overlay(engine)
    except SQLAlchemyError:
        logging.getLogger(__name__).warning("club changes not loaded", exc_info=True)
        return NO_CHANGES


def _canonical(db: Db, club: Club) -> Club:
    """The club that `club` counts as now (another one, after a merge)."""
    alias = db.get(ClubAlias, club.name_key)
    return db.get_one(Club, alias.club_id) if alias else club


def _find(db: Db, name: str) -> Club | None:
    alias = db.get(ClubAlias, club_key(name))
    return db.get_one(Club, alias.club_id) if alias else None


def _new_club(db: Db, name: str, added_on_site: bool = False) -> Club:
    club = Club(name=name, name_key=club_key(name), added_on_site=added_on_site)
    db.add(club)
    db.flush()
    db.add(ClubAlias(name_key=club.name_key, club_id=club.id))
    db.flush()
    return club


def _club(db: Db, store: Store, name: str) -> Club:
    """The row for a club that is in the results, made if new."""
    found = _find(db, name)
    if found:
        return found
    detail = club_detail(store, name)
    if detail is None:
        raise HTTPException(404, "no such club")
    return _new_club(db, detail["name"])


def _owns(db: Db, user_id: int | None, club: Club) -> bool:
    return user_id is not None and db.get(ClubOwner, (club.id, user_id)) is not None


def _log(db: Db, user: User, action: str) -> None:
    db.add(AuditEntry(user_id=user.id, action=action[:500]))


def _move_out(db: Db, move: ClubMove) -> dict:
    return {"id": move.id, "status": move.status,
            "lifter": db.get_one(ClaimedLifter, move.lifter_id).name,
            "from": _canonical(db, db.get_one(Club, move.from_club_id)).name,
            "to": _canonical(db, db.get_one(Club, move.to_club_id)).name,
            "moved_on": move.moved_on}


def _may_accept(db: Db, user: User, move: ClubMove) -> bool:
    """An admin, or the owner of a side that the person asking does not own."""
    if user.is_admin:
        return True
    sides = [_canonical(db, db.get_one(Club, i)) for i in (move.from_club_id, move.to_club_id)]
    return any(_owns(db, user.id, c) and not _owns(db, move.requested_by, c) for c in sides)


def _owns_a_side(db: Db, user: User, move: ClubMove) -> bool:
    return any(_owns(db, user.id, _canonical(db, db.get_one(Club, i)))
               for i in (move.from_club_id, move.to_club_id))


def mount_club_admin(app: FastAPI, engine: Engine,
                     current_user: Callable[[Request], User | None],
                     from_our_page: Callable) -> None:
    app.state.club_overlay = lambda: _public_overlay(engine)
    signed_in, admin = guards(current_user)
    changes = [Depends(from_our_page)]

    @app.get("/api/club-status", tags=["club owners"])
    def club_status(name: str, user: User | None = Depends(current_user)):
        owner, waiting = False, False
        with Db(engine) as db:
            club = _find(db, name)
            if user and club:
                owner = _owns(db, user.id, club)
                waiting = db.scalar(select(ClubRequest.id).where(
                    ClubRequest.user_id == user.id, ClubRequest.club_id == club.id,
                    ClubRequest.status == "pending")) is not None
        return {"owner": owner, "waiting": waiting}

    @app.post("/api/club-requests/own", status_code=201, tags=["club owners"],
              dependencies=changes)
    def ask_to_own(body: NameIn, user: User = Depends(signed_in),
                   store: Store = Depends(get_store)):
        with Db(engine) as db:
            club = _club(db, store, body.name)
            if _owns(db, user.id, club):
                raise HTTPException(409, "you already manage this club")
            if db.scalar(select(ClubRequest.id).where(
                    ClubRequest.user_id == user.id, ClubRequest.club_id == club.id,
                    ClubRequest.status == "pending")):
                raise HTTPException(409, "already waiting")
            db.add(ClubRequest(user_id=user.id, club_id=club.id))
            db.commit()

    @app.post("/api/club-requests/new", status_code=201, tags=["club owners"],
              dependencies=changes)
    def ask_for_new_club(body: NameIn, user: User = Depends(signed_in),
                         store: Store = Depends(get_store)):
        name = " ".join(body.name.split())
        with Db(engine) as db:
            if _find(db, name) or club_detail(store, name):
                raise HTTPException(409, "that club already exists")
            if not db.scalar(select(ClubOwner.club_id).where(ClubOwner.user_id == user.id)):
                raise HTTPException(403, "only club owners can ask for a new club")
            db.add(ClubRequest(user_id=user.id, new_name=name))
            db.commit()

    @app.get("/api/my/clubs", tags=["club owners"])
    def my_clubs(user: User = Depends(signed_in), store: Store = Depends(get_store)):
        overlay = load_overlay(engine)
        with Db(engine) as db:
            owned = [c for c in db.scalars(
                select(Club).join(ClubOwner, ClubOwner.club_id == Club.id)
                .where(ClubOwner.user_id == user.id).order_by(Club.name))
                if _canonical(db, c).id == c.id]
            clubs = []
            for club in owned:
                merged = db.scalars(select(Club.name).join(
                    ClubAlias, ClubAlias.name_key == Club.name_key)
                    .where(ClubAlias.club_id == club.id, Club.id != club.id)).all()
                clubs.append({"name": club.name, "merged": sorted(merged)})
            moves = [{**_move_out(db, m), "can_accept": _may_accept(db, user, m)}
                     for m in db.scalars(select(ClubMove).where(
                         ClubMove.status != "rejected").order_by(ClubMove.id))
                     if m.requested_by == user.id or _owns_a_side(db, user, m)]
            new = db.scalars(select(ClubRequest.new_name).where(
                ClubRequest.user_id == user.id, ClubRequest.status == "pending",
                ClubRequest.new_name.is_not(None))).all()
        return {"clubs": clubs, "moves": moves, "waiting_new": new,
                "all_clubs": sorted(c["name"] for c in list_clubs(store, overlay))}

    @app.post("/api/clubs/merge", status_code=204, tags=["club owners"], dependencies=changes)
    def merge(body: MergeIn, user: User = Depends(signed_in),
              store: Store = Depends(get_store)):
        """Count `absorb` as another spelling of `keep`, for all results."""
        with Db(engine) as db:
            keep, absorb = _club(db, store, body.keep), _club(db, store, body.absorb)
            if keep.id == absorb.id:
                raise HTTPException(409, "that is the same club")
            if not user.is_admin and not (_owns(db, user.id, keep)
                                          and _owns(db, user.id, absorb)):
                raise HTTPException(403, "you must manage both clubs")
            db.execute(update(ClubAlias).where(ClubAlias.club_id == absorb.id)
                       .values(club_id=keep.id))
            _log(db, user, f"merged {absorb.name!r} into {keep.name!r}")
            db.commit()

    @app.post("/api/clubs/split", status_code=204, tags=["club owners"], dependencies=changes)
    def split(body: NameIn, user: User = Depends(signed_in)):
        """Undo a merge for one spelling."""
        with Db(engine) as db:
            home = db.scalar(select(Club).where(Club.name_key == club_key(body.name)))
            now = _canonical(db, home) if home else None
            if home is None or now is None or now.id == home.id:
                raise HTTPException(404, "that club is not merged into another")
            if not user.is_admin and not _owns(db, user.id, now):
                raise HTTPException(403, "you do not manage this club")
            db.get_one(ClubAlias, home.name_key).club_id = home.id
            _log(db, user, f"split {home.name!r} from {now.name!r}")
            db.commit()

    @app.post("/api/moves", status_code=201, tags=["club owners"], dependencies=changes)
    def move(body: MoveIn, user: User = Depends(signed_in), store: Store = Depends(get_store)):
        """From the lifter's current club to another. Applies at once when you manage both."""
        overlay = load_overlay(engine)
        results = store.athlete_results(body.sex, body.name)
        who = person_key(body.sex, body.name)
        here = current_clubs(store, overlay).get(who)
        if not results or here is None:
            raise HTTPException(404, "no such lifter with a club")
        if body.moved_on > datetime.now(ZoneInfo("Europe/Sofia")).date():
            raise HTTPException(400, "the date is in the future")
        last = max([rec.meet.date for rec, x in results if rec.meet.date and x.club]
                   + [m.when for m in overlay.moves if m.person == who], default=date.min)
        if body.moved_on < last:
            raise HTTPException(400, f"the date must be {last} or later")
        with Db(engine) as db:
            source = _find(db, here) or _club(db, store, here)
            target = _club(db, store, body.to)
            if source.id == target.id:
                raise HTTPException(409, "the lifter is already in that club")
            mine = [_owns(db, user.id, c) for c in (source, target)]
            if not user.is_admin and not any(mine):
                raise HTTPException(403, "you manage neither club")
            status = "approved" if user.is_admin or all(mine) else "pending"
            row = lifter_row(db, store, body.sex, body.name)
            db.add(ClubMove(lifter_id=row.id, from_club_id=source.id, to_club_id=target.id,
                            moved_on=body.moved_on, status=status, requested_by=user.id))
            try:
                db.flush()
            except IntegrityError:
                raise HTTPException(409, "a move of this lifter is already waiting") from None
            _log(db, user, f"move of {row.name!r} from {source.name!r} to {target.name!r}: "
                           f"{status}")
            db.commit()
        return {"status": status}

    @app.post("/api/moves/{move_id}", status_code=204, tags=["club owners"],
              dependencies=changes)
    def decide_move(move_id: int, body: DecisionIn, user: User = Depends(signed_in)):
        """Rejecting an approved move undoes it."""
        with Db(engine) as db:
            item = db.get(ClubMove, move_id)
            if item is None or item.status == "rejected":
                raise HTTPException(404, "no such move")
            if body.action == "approve":
                allowed = item.status == "pending" and _may_accept(db, user, item)
            else:
                allowed = (user.is_admin or item.requested_by == user.id
                           or _owns_a_side(db, user, item))
            if not allowed:
                raise HTTPException(403, "not yours to decide")
            item.status = "approved" if body.action == "approve" else "rejected"
            _log(db, user, f"move {item.id} {item.status}")
            db.commit()

    @app.get("/api/admin/clubs", tags=["admin"], dependencies=[Depends(admin)])
    def admin_clubs():
        with Db(engine) as db:
            requests = [
                {"id": r.id, "email": email, "new": r.new_name is not None,
                 "name": r.new_name or _canonical(db, db.get_one(Club, r.club_id)).name}
                for r, email in db.execute(
                    select(ClubRequest, User.email).join(User, User.id == ClubRequest.user_id)
                    .where(ClubRequest.status == "pending").order_by(ClubRequest.id))]
            owners = [{"club": club.name, "club_id": club.id, "email": email, "user_id": uid}
                      for club, email, uid in db.execute(
                          select(Club, User.email, User.id)
                          .join(ClubOwner, ClubOwner.club_id == Club.id)
                          .join(User, User.id == ClubOwner.user_id).order_by(Club.name))]
            moves = [_move_out(db, m) for m in db.scalars(select(ClubMove).where(
                ClubMove.status != "rejected").order_by(ClubMove.id))]
            log = [{"at": e.at, "email": email, "action": e.action}
                   for e, email in db.execute(
                       select(AuditEntry, User.email)
                       .outerjoin(User, User.id == AuditEntry.user_id)
                       .order_by(AuditEntry.id.desc()).limit(30))]
        return {"requests": requests, "owners": owners, "moves": moves, "log": log}

    @app.post("/api/admin/club-requests/{request_id}", status_code=204, tags=["admin"],
              dependencies=changes)
    def decide_request(request_id: int, body: DecisionIn, user: User = Depends(admin)):
        with Db(engine) as db:
            item = db.get(ClubRequest, request_id)
            if item is None or item.status != "pending":
                raise HTTPException(404, "no such request")
            item.status = "approved" if body.action == "approve" else "rejected"
            name = item.new_name or _canonical(db, db.get_one(Club, item.club_id)).name
            if item.status == "approved":
                if item.new_name is not None:
                    if _find(db, name):
                        raise HTTPException(409, "that club already exists")
                    club = _new_club(db, name, added_on_site=True)
                else:
                    club = _canonical(db, db.get_one(Club, item.club_id))
                if not _owns(db, item.user_id, club):
                    db.add(ClubOwner(club_id=club.id, user_id=item.user_id))
            _log(db, user, f"request for {name!r} {item.status}")
            db.commit()

    @app.delete("/api/admin/clubs/{club_id}/owners/{user_id}", status_code=204,
                tags=["admin"], dependencies=changes)
    def remove_owner(club_id: int, user_id: int, user: User = Depends(admin)):
        with Db(engine) as db:
            db.execute(delete(ClubOwner).where(
                ClubOwner.club_id == club_id, ClubOwner.user_id == user_id))
            _log(db, user, f"removed owner {user_id} of club {club_id}")
            db.commit()
