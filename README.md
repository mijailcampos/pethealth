# PetHealth

A medication tracker for people who care for a pet with a chronic illness.
It records every dose, keeps the pill count of each box and warns before the pills run out.

No ads, no account, runs locally. All demo data is made up. The app does **not** recommend doses.

## Run it

```bash
./run.sh --seed     # first time: installs deps, builds, adds demo data ("Rex")
./run.sh            # afterwards
```

Open http://127.0.0.1:8000. Requires Python 3.11+ and Node 18+.

Development with hot reload:

```bash
cd backend && .venv/bin/uvicorn app.main:app --reload     # API on :8000
cd frontend && npm run dev                                 # UI on :5173 (proxies /api)
```

## Tests

```bash
cd backend && .venv/bin/pytest
```

## What works today (milestone 1)

- Pets and their medications: strength, pills per dose (fractions such as 0.5 or 1.25),
  daily times, start date, optional end date for temporary treatments, prescription flag.
- **Due doses**: any scheduled dose of the last 24 h that was not recorded is shown as due.
- **Record a dose** as *taken*, *spat out* (the pill is gone but the pet did not take it) or
  *skipped* (no pill used). The same dose cannot be recorded twice. Mistakes can be undone.
- **Pill count**: every dose updates the stock. A new box adds pills; a manual count sets the
  real number (both are kept as stock events).
- **Run-out forecast**: doses left, the first dose the box will not cover, and days left,
  with yellow/red warnings at 7 and 2 days.
- History of recorded doses.

## Architecture

```
backend/   FastAPI + SQLite (standard sqlite3)
  app/schedule.py   pure scheduling logic (next dose, run-out forecast)
  app/main.py       REST API under /api, also serves the built frontend
  app/db.py         schema
  tests/            pytest: schedule logic and API
frontend/  Vue 3 + Vite, single page
```

## Roadmap

2. Several caregivers for the same pet, and seeing whether each one is connected.
3. Offline first: doses recorded without internet are kept on the device and sent when it
   reconnects. Each dose has one of four states: *confirmed*, *pending transmission*,
   *status unknown*, *check-in overdue*.
4. Conflicts and pill-count checks: if two caregivers record the same dose offline, keep both
   records, warn about a possible double dose and ask both what happened, using a pill count
   as evidence; ask for control counts at half and near the end of a box; warn one week before
   the pills run out (earlier around holidays).

## License

MIT
