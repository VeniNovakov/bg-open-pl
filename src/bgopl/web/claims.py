"""Linking an account to a lifter: the user asks, an admin approves."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import Engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as Db

from ..db.models import Claim, ClaimedLifter, User
from .deps import get_store
from .store import Store

ACTIVE = ("pending", "approved")


class LifterIn(BaseModel):
    sex: Literal["F", "M", "U"]
    name: str


class DecisionIn(BaseModel):
    action: Literal["approve", "reject"]


class NameIn(BaseModel):
    name: str


def _key(name: str) -> str:
    return name.casefold().strip()


def lifter_row(db: Db, store: Store, sex: str, name: str) -> ClaimedLifter:
    """The row for a lifter who is in the results (hidden lifters are not), made if new."""
    results = store.athlete_results(sex, name)
    if not results:
        raise HTTPException(404, "no such lifter in the results")
    row = db.scalar(select(ClaimedLifter).where(
        ClaimedLifter.sex == sex, ClaimedLifter.name_key == _key(name)))
    if row is None:
        row = ClaimedLifter(sex=sex, name_key=_key(name), name=results[0][1].name)
        db.add(row)
        db.flush()
    return row


def _approved(db: Db, lifter_id: int) -> Claim | None:
    return db.scalar(select(Claim).where(Claim.lifter_id == lifter_id, Claim.status == "approved"))


def guards(current_user: Callable[[Request], User | None]) -> tuple[Callable, Callable]:
    """Dependencies that require a signed-in user, and an admin."""
    def signed_in(user: User | None = Depends(current_user)) -> User:
        if user is None:
            raise HTTPException(401, "sign in first")
        return user

    def admin(user: User = Depends(signed_in)) -> User:
        if not user.is_admin:
            raise HTTPException(403, "admins only")
        return user

    return signed_in, admin


def mount_claims(app: FastAPI, engine: Engine,
                 current_user: Callable[[Request], User | None],
                 from_our_page: Callable) -> None:
    signed_in, admin = guards(current_user)
    changes = [Depends(from_our_page)]

    @app.get("/api/claims/lifter", tags=["claims"])
    def lifter_status(sex: str, name: str, user: User | None = Depends(current_user)):
        """Whether the lifter is claimed, and where the signed-in user stands."""
        claimed, mine, has_other = False, None, False
        with Db(engine) as db:
            row = db.scalar(select(ClaimedLifter).where(
                ClaimedLifter.sex == sex, ClaimedLifter.name_key == _key(name)))
            if row is not None:
                claimed = _approved(db, row.id) is not None
            if user is not None:
                for claim in db.scalars(select(Claim).where(Claim.user_id == user.id)
                                        .order_by(Claim.id)):
                    if row is not None and claim.lifter_id == row.id:
                        mine = claim.status
                    elif claim.status in ACTIVE:
                        has_other = True
        can_claim = (user is not None and not claimed and not has_other
                     and mine not in ACTIVE)
        return {"claimed": claimed, "mine": mine, "can_claim": can_claim}

    @app.post("/api/claims", status_code=201, tags=["claims"], dependencies=changes)
    def create_claim(body: LifterIn, user: User = Depends(signed_in),
                     store: Store = Depends(get_store)):
        with Db(engine) as db:
            row = lifter_row(db, store, body.sex, body.name)
            if _approved(db, row.id):
                raise HTTPException(409, "this lifter is already claimed")
            db.add(Claim(user_id=user.id, lifter_id=row.id))
            try:
                db.commit()
            except IntegrityError:
                raise HTTPException(409, "you already have a claim") from None
        return {"status": "pending"}

    @app.delete("/api/claims/mine", status_code=204, tags=["claims"], dependencies=changes)
    def withdraw(user: User = Depends(signed_in)):
        with Db(engine) as db:
            for claim in db.scalars(select(Claim).where(
                    Claim.user_id == user.id, Claim.status.in_(ACTIVE))):
                db.delete(claim)
            db.commit()

    @app.get("/api/admin/claims", tags=["admin"], dependencies=[Depends(admin)])
    def list_claims(store: Store = Depends(get_store)):
        """Waiting and approved claims, the waiting ones first."""
        with Db(engine) as db:
            rows = db.execute(
                select(Claim, User.email, ClaimedLifter)
                .join(User, User.id == Claim.user_id)
                .join(ClaimedLifter, ClaimedLifter.id == Claim.lifter_id)
                .where(Claim.status.in_(ACTIVE))
                .order_by(Claim.status.desc(), Claim.id)).all()
            return [{"id": claim.id, "status": claim.status, "email": email,
                     "sex": lifter.sex, "name": lifter.name,
                     "found": bool(store.athlete_results(lifter.sex, lifter.name)),
                     "created_at": claim.created_at} for claim, email, lifter in rows]

    @app.post("/api/admin/claims/{claim_id}", status_code=204, tags=["admin"],
              dependencies=changes)
    def decide(claim_id: int, body: DecisionIn, user: User = Depends(admin)):
        """Approving turns down the others waiting for the same lifter. Rejecting an approved
        claim revokes it."""
        with Db(engine) as db:
            claim = db.get(Claim, claim_id)
            if claim is None or claim.status not in ACTIVE:
                raise HTTPException(404, "no such claim")
            now = datetime.now(UTC)
            claim.status = "approved" if body.action == "approve" else "rejected"
            claim.decided_at, claim.decided_by = now, user.id
            try:
                db.flush()
            except IntegrityError:
                raise HTTPException(409, "this lifter is already claimed") from None
            if claim.status == "approved":
                db.execute(update(Claim).where(
                    Claim.lifter_id == claim.lifter_id, Claim.status == "pending")
                    .values(status="rejected", decided_at=now, decided_by=user.id))
            db.commit()

    @app.put("/api/admin/claims/{claim_id}/lifter", status_code=204, tags=["admin"],
             dependencies=[*changes, Depends(admin)])
    def repoint(claim_id: int, body: NameIn, store: Store = Depends(get_store)):
        """For a lifter who was renamed in the data."""
        with Db(engine) as db:
            claim = db.get(Claim, claim_id)
            if claim is None:
                raise HTTPException(404, "no such claim")
            sex = db.get_one(ClaimedLifter, claim.lifter_id).sex
            claim.lifter_id = lifter_row(db, store, sex, body.name).id
            try:
                db.commit()
            except IntegrityError:
                raise HTTPException(409, "that lifter is already claimed") from None
