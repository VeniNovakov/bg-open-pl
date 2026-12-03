"""Bench-press-only meets: cell C of the date row says "B"; total and points are bench only."""

import math
from decimal import Decimal

import openpyxl
import pytest
from helpers_standard import clean_blocks, klass, lifter, section, write_standard

from bgopl.parse_standard import parse_standard
from bgopl.points import ipf_gl_points
from bgopl.validate_standard import validate_standard


def bench_points(sex, equipment, bw, total):
    pts = ipf_gl_points(sex, equipment, Decimal(str(bw)), Decimal(str(total)), "B")
    return float(round(pts, 2))


def write_bench(path, *, date="2026-02-02", points="auto", event_cell="B"):
    blocks = [
        section("Men"),
        klass(83.0),
        lifter("Bench Hero", 80.0, [], [150, 160, -165], [], place=1, sex="M", category=83.0,
               total=160, points=bench_points("M", "classic", 80.0, 160) if points == "auto" else points,
               team=None),
        lifter("Bench Second", 82.0, [], [120, 130, 135], [], place=2, sex="M", category=83.0,
               total=135, points=bench_points("M", "classic", 82.0, 135), team=None),
    ]
    write_standard(path, blocks, date=date)
    if event_cell:
        wb = openpyxl.load_workbook(path)
        wb.active["C2"] = event_cell
        wb.save(path)
    return path


def test_bench_coefficients_follow_the_ipf_gl_formula():
    a, b, c = 320.98041, 281.40258, 0.01008          # men, classic bench press
    expected = 160 * 100 / (a - b * math.exp(-c * 80.0))
    got = ipf_gl_points("M", "classic", Decimal("80"), Decimal("160"), "B")
    assert abs(float(got) - expected) < 1e-3
    # the same lifter scores differently on the full-power table
    assert got != ipf_gl_points("M", "classic", Decimal("80"), Decimal("160"))


def test_event_cell_marks_a_bench_meet(tmp_path):
    meet = parse_standard(write_bench(tmp_path / "b.xlsx"))
    assert meet.event == "B"
    assert {x.event for x in meet.lifters} == {"B"}
    issues = [i for i in meet.issues + validate_standard(meet) if i.severity.value == "error"]
    assert issues == []                                # no "TOTAL_WITHOUT_ALL_LIFTS", points fit


def test_without_the_cell_a_meet_is_full_power(tmp_path):
    meet = parse_standard(write_bench(tmp_path / "b.xlsx", event_cell=None))
    assert meet.event == "SBD"


def test_wrong_bench_points_are_reported(tmp_path):
    meet = parse_standard(write_bench(tmp_path / "b.xlsx", points=99.99))
    codes = {i.code for i in validate_standard(meet)}
    assert "POINTS_MISMATCH" in codes


@pytest.fixture
def client(tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from bgopl.web.app import create_app
    folder = tmp_path / "data"
    folder.mkdir()
    write_standard(folder / "a.xlsx", clean_blocks())
    write_bench(folder / "b.xlsx")
    return TestClient(create_app(folder))


def test_rankings_keep_the_events_apart(client):
    full = {r["lifter"]["name"] for r in client.get("/api/rankings").json()}
    bench = client.get("/api/rankings?event=B").json()
    assert "Bench Hero" not in full and "Anna First" in full
    assert [r["lifter"]["name"] for r in bench] == ["Bench Hero", "Bench Second"]
    assert {r["lifter"]["event"] for r in bench} == {"B"}
    assert client.get("/api/rankings?event=X").status_code == 422


def test_weight_classes_depend_on_the_event(client):
    assert client.get("/api/rankings/classes?event=B").json() == ["83"]
    assert "83" in client.get("/api/rankings/classes").json()
    assert client.get("/api/rankings?event=B&weight_class=74").json() == []
