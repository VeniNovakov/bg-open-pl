# BG Open Powerlifting

Bulgarian powerlifting results database, API and website, built from БФСТ (Bulgarian Powerlifting
Federation) xlsx protocols. A standalone portfolio project by Venelin, local-only and close to
deployment. The CV may claim only what is actually built here.

## Rules for every session

- Work only inside this repo folder. Do not read or write outside it.
- Athlete names, birth years and bodyweights are GDPR personal data.
  - `data/`, `*.xlsx` and `hide.txt` stay out of git and out of the Docker image.
  - Never edit the raw source files. Scripts write new files next to them.
- No personal email in source. Contact comes from the `BGOPL_CONTACT` env var (shown by
  `/api/info`, and used only in the OPL fetcher's User-Agent).
- Never put storage keys or secrets in chat or project files.
- Ask for what you need instead of guessing. If a tool call is rejected, stop and wait.
- The user commits. Suggest a message, do not run `git commit` unless asked. Commit
  trailers (when asked): `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Keep changes minimal: no leftover or duplicate files, no unused imports.

## Layout

- `src/bgopl/` Python package
  - `parse_standard.py`, `validate_standard.py`, `models.py`, `points.py` (IPF GL), `views.py`:
    parse and validate protocols.
  - `web/`: FastAPI app. `app.py` (`create_app`), `api.py` (routes), `store.py` (in-memory
    data), `schemas.py`, `external.py` (OPL snapshot reader), `athlete.py`,
    `clubs.py` (club pages; current club = the latest result, or a later approved move; merges
    and moves come in as an `Overlay`, the results never change).
  - `db/`: SQLAlchemy models (accounts, claims, club ownership) and Alembic migrations
    (`alembic.ini` at the root, Postgres from `compose.yaml`), `make_admin.py`.
  - `web/auth.py` (settings; sign-in is off unless configured) and `web/login.py` (Google
    OAuth, server-side sessions; POSTs need `X-Requested-With: bgopl`). Not yet built:
    account deletion, privacy notice, rate limiting.
  - `web/claims.py`: a user claims a lifter, an admin approves at `/app/admin`. `lifters` rows
    give claimed lifters a permanent ID; after a rename in the data, re-point on the admin page.
  - `web/club_admin.py`: admins grant club ownership; owners merge clubs they own, move
    lifters (needs the other owner or an admin unless they own both) and ask for new clubs.
    UI at `/app/my-clubs` and `/app/admin`. Changes go to `audit_log`.
  - `tests/`: pytest suite (`test_db.py`, `test_login.py`, `test_claims.py`,
    `test_club_admin.py` need `BGOPL_TEST_DSN`).
- `frontend/`: Angular 20 app served under `/app/`. Pages in `src/app/pages/`, shared
  components in `src/app/shared/`, global theme in `src/styles.css`.
- `scripts/`
  - `normalise_source.py` `<repo_root_with_src> <source_dir> <out_dir> <manifest.csv>`:
    cleans source xlsx into `data/results` and splits same-name people with
    `athlete_aliases.csv`.
  - `parse_new.py`, `bpl_convert.py`: convert new protocols.
  - `fetch_opl_records.py`: refresh job for OpenPowerlifting records (see below).
  - `data_manifest.csv`: source manifest. `organize_data.py` is a finished one-off.
- `data/` (git-ignored): `results/` = loaded meets, `partial/` = best-only meets (not
  loaded), `external/opl_records.json` = OPL snapshot.

## Run

- Backend: `python -m bgopl.web data/results` (point it at `data/results`, not `data/`; the
  loader reads only `*.xlsx` directly in the folder). API docs at `/docs`.
- Tests: `python -m pytest src/bgopl/tests` (last known: 143 passed, 1 skipped).
- Frontend: from `frontend/`, `npm run build:app`. Site at `/app/`.
- Docker: see `README.md` (data is mounted, never baked in).
- Env vars: `BGOPL_DATA_DIR`, `BGOPL_SUPPRESS_FILE`, `BGOPL_FRONTEND_DIR`, `BGOPL_CONTACT`,
  `BGOPL_EXTERNAL_RECORDS`, `BGOPL_DATABASE_URL`,
  `BGOPL_GOOGLE_CLIENT_ID`, `BGOPL_GOOGLE_CLIENT_SECRET`, `BGOPL_BASE_URL`.
- Python 3.14 in `.venv`, macOS and zsh on the user's machine.

## Domain notes

- Athletes are keyed by `(sex, name.casefold())`. Two different people with the same name
  must get different names in the data (see `athlete_aliases.csv`, which appends " (label)").
- Events: `SBD` full power, `B` bench only. Bench-only meets are ranked on their own
  coefficients. Equipment: `classic`, `equipped`.
- Sub-junior is 13–18 (includes the 18–19 page).
- Known source problems: 24 `BEST_NOT_MAX_GOOD` errors in the 2025-04-11 Gorna Oryahovitsa
  file (blank attempts), and the 2015-04-04 file shows a 920 kg total.

## OpenPowerlifting (OPL) records

- A refresh job writes `data/external/opl_records.json` (outside git); the API serves it at
  `/api/external-records` and re-reads it when the file changes. A missing or corrupt file
  keeps the last good snapshot.
- Run on the user's machine (the cloud sandbox cannot reach OPL):
  `BGOPL_CONTACT="you@example.com" python scripts/fetch_opl_records.py --debug`
  and `--equipment single` for equipped. Exit 0 = all fresh, 1 = written but some pages stale,
  2 = not written.
- URL patterns: `/records/<raw|single>/ipf-classes/bulgarianpf[/women][/<age>]`. Equipped is
  `single`, not `single-ply`. Women's `/women` goes before the age.
- The Records page merges these into the main table as EPF/IPF "set abroad" records, with a
  badge and a link to OPL. Not yet confirmed on real equipped output.

## Frontend notes

- Style is "sporty and bold": plate colours as the lift code (squat red, bench blue, deadlift
  yellow), black header, system fonts only (no external requests). Tokens are CSS variables in
  `styles.css`, with dark mode via `prefers-color-scheme`.
- Athlete page has an SVG route map (`shared/route-map.ts`, `geo.ts`): Natural Earth outline,
  a gazetteer of Bulgarian towns, straight-line distances.
- Angular quirk: interfaces must be declared before the `@Injectable`/`@Component` decorator.
  In `records.ts` the local interface is `RecordEntry` because `Record` is shadowed.
- Any spec that mocks the API needs `/api/external-records` added.

## Open items

- Delete stale stubs: `frontend/src/app/external-records.ts`, `external-records.data.ts`,
  `external-records.generated.ts`, `external-types.ts`, and `data/bench/`.
- Confirm the three Martin Dimitrov labels in `scripts/athlete_aliases.csv` (МНГ, НСА,
  Стронг) and whether the 2005-born НСА lifter and the Стронг junior are the same person.
- Run the equipped OPL fetch and fix the parser if any page yields 0 records. The women's
  all-ages URL is a guess.
- Optional, awaiting a go-ahead: load best-only meets from `data/partial/`, international
  meets on athlete profiles (needs the OPL bulk CSV and name matching), national meets map,
  athlete-profile design (birth year or nationality in sources, records scope, Postgres vs
  SQLite), privacy pass, rate limiting, health endpoint, CI, docker compose, frontend specs.
- `web/athlete.py` is keyed by equipment only, not by event.
