"""PetHealth API: pets, medications, doses and stock (single user, milestone 1)."""
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from . import db, schedule

app = FastAPI(title="PetHealth", version="0.1.0")

# One shared connection is enough for a single-user local app.
_conn: sqlite3.Connection | None = None
LOOKBACK = timedelta(hours=24)  # unrecorded doses older than this are no longer shown as due


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = db.connect()
        db.init_db(_conn)
    return _conn


def get_now() -> datetime:
    return datetime.now().replace(second=0, microsecond=0)


# ---------- schemas ----------

class PetIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    species: str = "dog"
    notes: str = ""


class MedicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    strength: str = ""
    pills_per_dose: float = Field(gt=0, le=20)
    times: str  # "07:00,19:00"
    stock: float = Field(ge=0)
    needs_prescription: bool = False
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("times")
    @classmethod
    def valid_times(cls, v: str) -> str:
        try:
            parsed = schedule.parse_times(v)
        except (ValueError, TypeError) as e:
            raise ValueError(f"times must look like '07:00,19:00' ({e})")
        return ",".join(t.strftime("%H:%M") for t in parsed)


class DoseIn(BaseModel):
    scheduled_for: datetime
    status: Literal["taken", "spat_out", "skipped"]
    note: str = ""


class StockIn(BaseModel):
    kind: Literal["restock", "correction"]
    pills: float = Field(ge=0)
    note: str = ""


# ---------- helpers ----------

def _row(r: sqlite3.Row | None) -> dict:
    return dict(r) if r else {}


def _medication_or_404(conn, med_id: int) -> sqlite3.Row:
    med = conn.execute("SELECT * FROM medications WHERE id = ?", (med_id,)).fetchone()
    if not med:
        raise HTTPException(404, "medication not found")
    return med


def _recorded_slots(conn, med_id: int, since: datetime) -> set[str]:
    rows = conn.execute(
        "SELECT scheduled_for FROM doses WHERE medication_id = ? AND scheduled_for >= ?",
        (med_id, since.isoformat()),
    ).fetchall()
    return {r["scheduled_for"] for r in rows}


def medication_status(conn, med: sqlite3.Row, now: datetime) -> dict:
    """Medication plus: due (overdue) doses, next dose and run-out forecast."""
    times = schedule.parse_times(med["times"])
    start = date.fromisoformat(med["start_date"])
    end = date.fromisoformat(med["end_date"]) if med["end_date"] else None
    since = now - LOOKBACK
    done = _recorded_slots(conn, med["id"], since)

    due, next_dose = [], None
    for slot in schedule.slots_from(times, since, start, end):
        if slot.isoformat() in done:
            continue
        if slot <= now:
            due.append(slot.isoformat())
        else:
            next_dose = slot.isoformat()
            break

    first_pending = datetime.fromisoformat(due[0]) if due else (
        datetime.fromisoformat(next_dose) if next_dose else now)
    forecast = schedule.run_out(times, med["stock"], med["pills_per_dose"],
                                first_pending, start, end)
    out = _row(med)
    out["needs_prescription"] = bool(out["needs_prescription"])
    out["active"] = bool(out["active"])
    out.update(due=due, next_dose=next_dose, forecast=forecast)
    return out


# ---------- routes ----------

@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/pets")
def list_pets(conn=Depends(get_conn)):
    return [_row(r) for r in conn.execute("SELECT * FROM pets ORDER BY name")]


@app.post("/api/pets", status_code=201)
def create_pet(pet: PetIn, conn=Depends(get_conn)):
    cur = conn.execute("INSERT INTO pets (name, species, notes) VALUES (?, ?, ?)",
                       (pet.name, pet.species, pet.notes))
    conn.commit()
    return _row(conn.execute("SELECT * FROM pets WHERE id = ?", (cur.lastrowid,)).fetchone())


@app.get("/api/pets/{pet_id}/medications")
def list_medications(pet_id: int, conn=Depends(get_conn), now=Depends(get_now)):
    meds = conn.execute(
        "SELECT * FROM medications WHERE pet_id = ? AND active = 1 ORDER BY name", (pet_id,)
    ).fetchall()
    return [medication_status(conn, m, now) for m in meds]


@app.post("/api/pets/{pet_id}/medications", status_code=201)
def create_medication(pet_id: int, med: MedicationIn, conn=Depends(get_conn),
                      now=Depends(get_now)):
    if not conn.execute("SELECT 1 FROM pets WHERE id = ?", (pet_id,)).fetchone():
        raise HTTPException(404, "pet not found")
    start = med.start_date or now.date()
    if med.end_date and med.end_date < start:
        raise HTTPException(422, "end_date is before start_date")
    cur = conn.execute(
        """INSERT INTO medications
           (pet_id, name, strength, pills_per_dose, times, stock, needs_prescription,
            start_date, end_date)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (pet_id, med.name, med.strength, med.pills_per_dose, med.times, med.stock,
         int(med.needs_prescription), start.isoformat(),
         med.end_date.isoformat() if med.end_date else None),
    )
    conn.commit()
    return medication_status(conn, _medication_or_404(conn, cur.lastrowid), now)


@app.post("/api/medications/{med_id}/deactivate")
def deactivate_medication(med_id: int, conn=Depends(get_conn)):
    _medication_or_404(conn, med_id)
    conn.execute("UPDATE medications SET active = 0 WHERE id = ?", (med_id,))
    conn.commit()
    return {"ok": True}


@app.post("/api/medications/{med_id}/doses", status_code=201)
def record_dose(med_id: int, dose: DoseIn, conn=Depends(get_conn), now=Depends(get_now)):
    med = _medication_or_404(conn, med_id)
    slot = dose.scheduled_for.replace(second=0, microsecond=0, tzinfo=None)
    times = schedule.parse_times(med["times"])
    if slot.time() not in times:
        raise HTTPException(422, f"{slot.time():%H:%M} is not a scheduled time for this medication")
    if slot > now + timedelta(hours=2):
        raise HTTPException(422, "cannot record a dose more than 2 hours in advance")

    # A spat-out pill is still gone from the box; a skipped dose uses no pills.
    pills = 0.0 if dose.status == "skipped" else med["pills_per_dose"]
    if pills > med["stock"] + 1e-9:
        raise HTTPException(409, "stock is lower than this dose: correct the pill count first")
    try:
        cur = conn.execute(
            """INSERT INTO doses (medication_id, scheduled_for, recorded_at, status, pills_used, note)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (med_id, slot.isoformat(), now.isoformat(), dose.status, pills, dose.note),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(409, "this dose was already recorded")
    conn.execute("UPDATE medications SET stock = stock - ? WHERE id = ?", (pills, med_id))
    conn.commit()
    return _row(conn.execute("SELECT * FROM doses WHERE id = ?", (cur.lastrowid,)).fetchone())


@app.delete("/api/doses/{dose_id}")
def undo_dose(dose_id: int, conn=Depends(get_conn)):
    """Undo a mistaken record: the pills go back to the stock."""
    dose = conn.execute("SELECT * FROM doses WHERE id = ?", (dose_id,)).fetchone()
    if not dose:
        raise HTTPException(404, "dose not found")
    conn.execute("UPDATE medications SET stock = stock + ? WHERE id = ?",
                 (dose["pills_used"], dose["medication_id"]))
    conn.execute("DELETE FROM doses WHERE id = ?", (dose_id,))
    conn.commit()
    return {"ok": True}


@app.get("/api/pets/{pet_id}/doses")
def pet_history(pet_id: int, limit: int = 50, conn=Depends(get_conn)):
    rows = conn.execute(
        """SELECT d.*, m.name AS medication_name FROM doses d
           JOIN medications m ON m.id = d.medication_id
           WHERE m.pet_id = ? ORDER BY d.scheduled_for DESC LIMIT ?""",
        (pet_id, min(limit, 500)),
    ).fetchall()
    return [_row(r) for r in rows]


@app.post("/api/medications/{med_id}/stock")
def change_stock(med_id: int, change: StockIn, conn=Depends(get_conn), now=Depends(get_now)):
    """restock: a new box (adds pills). correction: you counted the box (sets the number)."""
    med = _medication_or_404(conn, med_id)
    new_stock = med["stock"] + change.pills if change.kind == "restock" else change.pills
    conn.execute(
        "INSERT INTO stock_events (medication_id, kind, pills, recorded_at, note) VALUES (?, ?, ?, ?, ?)",
        (med_id, change.kind, change.pills, now.isoformat(), change.note),
    )
    conn.execute("UPDATE medications SET stock = ? WHERE id = ?", (new_stock, med_id))
    conn.commit()
    return medication_status(conn, _medication_or_404(conn, med_id), now)


# Serve the built frontend (npm run build) from the same port, if it exists.
_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _dist.is_dir():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
