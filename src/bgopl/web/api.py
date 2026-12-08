import os

from fastapi import Depends, FastAPI, HTTPException, Query, Response

from ..views import group_lifters
from .clubs import NO_CHANGES, Overlay, club_detail, list_clubs
from .deps import get_store
from .schemas import (
    ClassGroupOut,
    ClubBestOut,
    ClubOut,
    ClubSummaryOut,
    FindingOut,
    LifterOut,
    MeetOut,
    MeetSummaryOut,
    RankingRowOut,
    finding_out,
    lifter_out,
    meet_summary,
)
from .external import ExternalRecords, ExternalSnapshotOut
from .store import MeetRecord, Store


def mount_api(app: FastAPI, store: Store, external: ExternalRecords | None = None):
    contact = os.environ.get("BGOPL_CONTACT", "(contact address not set)")
    def record(slug: str) -> MeetRecord:
        rec = store.meets.get(slug)
        if rec is None:
            raise HTTPException(404, f"no meet {slug!r}")
        return rec

    @app.get("/api/meets", response_model=list[MeetSummaryOut], tags=["meets"])
    def api_meets():
        return [meet_summary(r) for r in
                sorted(store.meets.values(), key=lambda r: r.slug, reverse=True)]

    @app.get("/api/meets/{slug}", response_model=MeetOut, tags=["meets"])
    def api_meet(slug: str):
        rec = record(slug)
        classes = [ClassGroupOut(header=h, lifters=[lifter_out(x, slug) for x in members])
                   for h, members in group_lifters(rec.lifters)]
        return MeetOut(**meet_summary(rec).model_dump(), classes=classes)

    @app.get("/api/meets/{slug}/findings", response_model=list[FindingOut], tags=["meets"])
    def api_findings(slug: str):
        return [finding_out(i) for i in record(slug).findings if i.code != "SUMMARY"]

    @app.get("/api/rankings", response_model=list[RankingRowOut], tags=["rankings"])
    def list_rankings(sex: str | None = Query(None, pattern="^[FM]$"),
                    equipment: str = Query("classic", pattern="^(classic|equipped)$"),
                    division: str | None = None,
                    weight_class: str | None = None,
                    event: str = Query("SBD", pattern="^(SBD|B)$"),
                    limit: int = Query(50, ge=1, le=500),
                    store: Store = Depends(get_store)):
        rows = store.rankings(sex, equipment, division, weight_class, event)[:limit]
        return [RankingRowOut(rank=i, lifter=lifter_out(x, rec.slug))
                for i, (rec, x) in enumerate(rows, 1)]
    
    @app.get("/api/rankings/classes", response_model=list[str], tags=["rankings"])
    def list_weight_classes(sex: str | None = Query(None, pattern="^[FM]$"),
                        equipment: str = Query("classic", pattern="^(classic|equipped)$"),
                        division: str | None = None,
                        event: str = Query("SBD", pattern="^(SBD|B)$"),
                        store: Store = Depends(get_store)):
        """Weight classes that have a ranked result, for the filter in the rankings table."""
        return store.weight_classes(sex, equipment, division, event)
    
    @app.get("/api/athletes/{sex}/{name}", response_model=list[LifterOut], tags=["athletes"])
    def api_athlete(sex: str, name: str):
        results = store.athlete_results(sex, name)
        if not results:
            raise HTTPException(404, "lifter not found")
        return [lifter_out(x, rec.slug) for rec, x in results]

    def overlay() -> Overlay:
        changes = getattr(app.state, "club_overlay", None)  # set when accounts are on
        return changes() if changes else NO_CHANGES

    @app.get("/api/clubs", response_model=list[ClubSummaryOut], tags=["clubs"])
    def api_clubs():
        return list_clubs(store, overlay())

    # The name is a query parameter because club names can hold dots and slashes.
    @app.get("/api/clubs/detail", response_model=ClubOut, tags=["clubs"])
    def api_club(name: str):
        club = club_detail(store, name, overlay())
        if club is None:
            raise HTTPException(404, "club not found")
        best = [ClubBestOut(sex=g["sex"], equipment=g["equipment"],
                            rows=[RankingRowOut(rank=i, lifter=lifter_out(x, rec.slug))
                                  for i, (rec, x) in enumerate(g["rows"], 1)])
                for g in club["best"]]
        return ClubOut(**{**club, "best": best})

    @app.get("/api/external-records", response_model=ExternalSnapshotOut, tags=["records"])
    def api_external_records(response: Response):
        """Records Bulgarian lifters set at EPF/IPF meets, from the last snapshot of
        OpenPowerlifting. Empty until the refresh job has run once."""
        response.headers["Cache-Control"] = "public, max-age=300"
        return external.get() if external else ExternalSnapshotOut()

    @app.get("/api/info", tags=["meta"])
    def api_info():
        return {"contact": contact, "meets": len(store.meets), "unreadable_files": len(store.failed)}

    