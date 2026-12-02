import os
import random
import sqlite3
import string
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import aiosqlite
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DB_PATH = Path(os.getenv("SQLITE_DB_PATH", str(BASE_DIR / "library_local.db")))


async def get_db():
    conn = await aiosqlite.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    await conn.execute("PRAGMA foreign_keys = ON;")
    return conn


async def init_and_seed_local_sql():
    conn = await get_db()
    try:
        await conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS zones (
                zone_id TEXT PRIMARY KEY,
                zone_name TEXT NOT NULL,
                description TEXT
            );

            CREATE TABLE IF NOT EXISTS time_slots (
                slot_id INTEGER PRIMARY KEY,
                slot_label TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS seats (
                seat_id TEXT PRIMARY KEY,
                zone_id TEXT NOT NULL,
                seat_label TEXT NOT NULL,
                capacity INTEGER NOT NULL DEFAULT 1,
                amenities TEXT,
                is_operational INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (zone_id) REFERENCES zones(zone_id)
            );

            CREATE TABLE IF NOT EXISTS students (
                roll_no TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                programme TEXT NOT NULL,
                semester INTEGER NOT NULL DEFAULT 3,
                email TEXT,
                user_role TEXT NOT NULL DEFAULT 'STUDENT'
            );

            CREATE TABLE IF NOT EXISTS bookings (
                booking_id TEXT PRIMARY KEY,
                roll_no TEXT NOT NULL,
                seat_id TEXT NOT NULL,
                slot_id INTEGER NOT NULL,
                booking_date TEXT NOT NULL,
                group_size INTEGER NOT NULL DEFAULT 1,
                checkin_pin TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'CONFIRMED',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (roll_no) REFERENCES students(roll_no),
                FOREIGN KEY (seat_id) REFERENCES seats(seat_id),
                FOREIGN KEY (slot_id) REFERENCES time_slots(slot_id)
            );

            CREATE TABLE IF NOT EXISTS booking_audit_log (
                log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_id TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                remarks TEXT,
                changed_at TEXT DEFAULT CURRENT_TIMESTAMP
            );

            INSERT OR IGNORE INTO zones (zone_id, zone_name, description) VALUES
              ('SILENT', 'Silent Reading Zone', 'Individual study carrels for focused reading'),
              ('GROUP', 'Collaborative Rooms', 'Group discussion rooms with displays and whiteboards'),
              ('DIGITAL', 'Digital & Coding Pods', 'Workstations with dual monitors and high-speed LAN');

            INSERT OR IGNORE INTO time_slots (slot_id, slot_label, start_time, end_time) VALUES
              (1, '09:00 AM - 12:00 PM', '09:00:00', '12:00:00'),
              (2, '12:00 PM - 03:00 PM', '12:00:00', '15:00:00'),
              (3, '03:00 PM - 06:00 PM', '15:00:00', '18:00:00'),
              (4, '06:00 PM - 09:00 PM', '18:00:00', '21:00:00');

            INSERT OR IGNORE INTO seats (seat_id, zone_id, seat_label, capacity, amenities, is_operational) VALUES
              ('S1', 'SILENT', 'Carrel S1', 1, 'Power Outlet, Reading Lamp', 1),
              ('S2', 'SILENT', 'Carrel S2', 1, 'Power Outlet, Reading Lamp', 1),
              ('S3', 'SILENT', 'Carrel S3', 1, 'Power Outlet, Window View', 1),
              ('S4', 'SILENT', 'Carrel S4', 1, 'Power Outlet, Reading Lamp', 1),
              ('G1', 'GROUP', 'Discussion Pod G1', 6, '65" Smart TV, Whiteboard, HDMI', 1),
              ('G2', 'GROUP', 'Discussion Pod G2', 6, '65" Smart TV, Whiteboard, HDMI', 1),
              ('G3', 'GROUP', 'Discussion Pod G3', 4, '43" Display, Glass Whiteboard', 1),
              ('G4', 'GROUP', 'Discussion Pod G4', 4, '43" Display, Glass Whiteboard', 1),
              ('D1', 'DIGITAL', 'Coding Pod D1', 1, 'Dual 24" Monitors, 1Gbps LAN', 1),
              ('D2', 'DIGITAL', 'Coding Pod D2', 1, 'Dual 24" Monitors, 1Gbps LAN', 1),
              ('D3', 'DIGITAL', 'Coding Pod D3', 1, 'Dual 24" Monitors, 1Gbps LAN', 1),
              ('D4', 'DIGITAL', 'Coding Pod D4', 1, 'Dual 24" Monitors, 1Gbps LAN', 1);

            INSERT OR IGNORE INTO students (roll_no, full_name, programme, semester, email, user_role) VALUES
              ('2501730453', 'Prachi Sharma', 'B.Tech CSE (AI & ML)', 3, '2501730453@krmu.edu.in', 'STUDENT');

            INSERT OR IGNORE INTO bookings (
                booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status
            ) VALUES (
                'KRMU-901001', '2501730453', 'D1', 1, date('now'), 1, '4530', 'CONFIRMED'
            );

            INSERT OR IGNORE INTO booking_audit_log (booking_id, old_status, new_status, remarks) VALUES
              ('KRMU-901001', NULL, 'CONFIRMED', 'Initial seed reservation for Prachi Sharma');

            DROP VIEW IF EXISTS vw_library_utilization_report;
            CREATE VIEW vw_library_utilization_report AS
            SELECT
                z.zone_id,
                z.zone_name,
                COUNT(DISTINCT s.seat_id) AS total_seats,
                COUNT(b.booking_id) AS total_bookings,
                COALESCE(SUM(CASE WHEN b.status IN ('CHECKED_IN', 'COMPLETED') THEN 1 ELSE 0 END), 0) AS checked_in_count,
                COALESCE(SUM(CASE WHEN b.status = 'CANCELLED' THEN 1 ELSE 0 END), 0) AS cancelled_count
            FROM zones z
            LEFT JOIN seats s ON s.zone_id = z.zone_id
            LEFT JOIN bookings b ON b.seat_id = s.seat_id
            GROUP BY z.zone_id, z.zone_name;
            """
        )
        await conn.commit()
    finally:
        await conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_and_seed_local_sql()
    yield


app = FastAPI(title="KRMU Central Library Seat Reservation API (Local SQL)", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class BookingCreate(BaseModel):
    roll_no: str = Field(..., min_length=3, max_length=20)
    full_name: str = Field(default="Prachi Sharma", min_length=1, max_length=100)
    programme: str = Field(default="B.Tech CSE (AI & ML)", min_length=1, max_length=100)
    seat_id: str = Field(..., min_length=1, max_length=10)
    slot_id: int = Field(..., ge=1, le=4)
    booking_date: str = Field(..., min_length=10, max_length=10)
    group_size: int = Field(default=1, ge=1, le=20)


class CheckInRequest(BaseModel):
    booking_id: str = Field(..., min_length=1, max_length=20)
    pin: str = Field(..., min_length=4, max_length=10)


class CancelRequest(BaseModel):
    reason: Optional[str] = Field(default="Cancelled by student", max_length=255)


@app.get("/api/health")
async def health_check():
    conn = await get_db()
    try:
        async with conn.execute("SELECT COUNT(*) AS seats FROM seats") as cur:
            row = await cur.fetchone()
        return {"status": "online", "database": "local_sql", "seats": row["seats"]}
    finally:
        await conn.close()


@app.get("/api/seats")
async def get_seats(date: str = Query(...), slot_id: int = Query(..., ge=1)):
    conn = await get_db()
    try:
        query = """
            SELECT
                s.seat_id,
                s.zone_id,
                z.zone_name,
                s.seat_label,
                s.capacity,
                s.amenities,
                s.is_operational,
                b.booking_id,
                b.roll_no AS booked_by,
                CASE WHEN b.booking_id IS NOT NULL THEN 1 ELSE 0 END AS is_booked
            FROM seats s
            JOIN zones z ON s.zone_id = z.zone_id
            LEFT JOIN bookings b
                ON s.seat_id = b.seat_id
               AND b.booking_date = ?
               AND b.slot_id = ?
               AND b.status IN ('CONFIRMED', 'CHECKED_IN')
            ORDER BY s.seat_id
        """
        async with conn.execute(query, (date, slot_id)) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await conn.close()


@app.get("/api/bookings/{roll_no}")
async def get_bookings_by_roll(roll_no: str):
    conn = await get_db()
    try:
        query = """
            SELECT
                b.booking_id,
                b.roll_no,
                st.full_name,
                b.seat_id,
                s.seat_label,
                b.slot_id,
                ts.slot_label,
                b.booking_date,
                b.group_size,
                b.checkin_pin,
                b.status,
                b.created_at
            FROM bookings b
            JOIN seats s ON b.seat_id = s.seat_id
            JOIN time_slots ts ON b.slot_id = ts.slot_id
            LEFT JOIN students st ON b.roll_no = st.roll_no
            WHERE b.roll_no = ?
            ORDER BY b.created_at DESC
        """
        async with conn.execute(query, (roll_no,)) as cur:
            rows = await cur.fetchall()
        return [dict(r) for r in rows]
    finally:
        await conn.close()


@app.post("/api/bookings", status_code=201)
async def create_booking(payload: BookingCreate):
    conn = await get_db()
    try:
        async with conn.execute(
            "SELECT capacity, is_operational FROM seats WHERE seat_id = ?",
            (payload.seat_id,),
        ) as cur:
            seat = await cur.fetchone()
        if not seat:
            raise HTTPException(status_code=404, detail="Seat not found.")
        if not seat["is_operational"]:
            raise HTTPException(status_code=400, detail="Seat is under maintenance.")
        if payload.group_size > seat["capacity"]:
            raise HTTPException(status_code=400, detail="Group size exceeds seat capacity.")

        async with conn.execute(
            """
            SELECT booking_id FROM bookings
            WHERE seat_id = ? AND booking_date = ? AND slot_id = ?
              AND status IN ('CONFIRMED', 'CHECKED_IN')
            """,
            (payload.seat_id, payload.booking_date, payload.slot_id),
        ) as cur:
            if await cur.fetchone():
                raise HTTPException(status_code=400, detail="Seat already booked for this date and slot.")

        async with conn.execute(
            """
            SELECT booking_id FROM bookings
            WHERE roll_no = ? AND booking_date = ? AND slot_id = ?
              AND status IN ('CONFIRMED', 'CHECKED_IN')
            """,
            (payload.roll_no, payload.booking_date, payload.slot_id),
        ) as cur:
            if await cur.fetchone():
                raise HTTPException(status_code=400, detail="Student already has an active reservation in this slot.")

        await conn.execute(
            """
            INSERT INTO students (roll_no, full_name, programme, semester, email, user_role)
            VALUES (?, ?, ?, 3, ?, 'STUDENT')
            ON CONFLICT(roll_no) DO UPDATE SET
                full_name = excluded.full_name,
                programme = excluded.programme
            """,
            (payload.roll_no, payload.full_name, payload.programme, f"{payload.roll_no.lower()}@krmu.edu.in"),
        )

        booking_id = "KRMU-" + "".join(random.choices(string.digits, k=6))
        pin = "".join(random.choices(string.digits, k=4))

        await conn.execute(
            """
            INSERT INTO bookings (
                booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'CONFIRMED')
            """,
            (booking_id, payload.roll_no, payload.seat_id, payload.slot_id, payload.booking_date, payload.group_size, pin),
        )
        await conn.execute(
            """
            INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
            VALUES (?, NULL, 'CONFIRMED', 'Booking created via local FastAPI SQL')
            """,
            (booking_id,),
        )
        await conn.commit()
        return {"message": "Booking confirmed", "booking_id": booking_id, "checkin_pin": pin}
    except HTTPException:
        await conn.rollback()
        raise
    except Exception as exc:
        await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        await conn.close()


@app.post("/api/bookings/checkin")
async def checkin_booking(payload: CheckInRequest):
    conn = await get_db()
    try:
        async with conn.execute(
            "SELECT checkin_pin, status FROM bookings WHERE booking_id = ?",
            (payload.booking_id,),
        ) as cur:
            booking = await cur.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found.")
        if booking["status"] != "CONFIRMED":
            raise HTTPException(status_code=400, detail="Booking is not in CONFIRMED state.")
        if booking["checkin_pin"] != payload.pin:
            raise HTTPException(status_code=400, detail="Invalid PIN.")

        await conn.execute("UPDATE bookings SET status = 'CHECKED_IN' WHERE booking_id = ?", (payload.booking_id,))
        await conn.execute(
            """
            INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
            VALUES (?, 'CONFIRMED', 'CHECKED_IN', 'Checked in via PIN')
            """,
            (payload.booking_id,),
        )
        await conn.commit()
        return {"message": "Checked in successfully"}
    except HTTPException:
        await conn.rollback()
        raise
    except Exception as exc:
        await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        await conn.close()


@app.patch("/api/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, payload: CancelRequest):
    conn = await get_db()
    try:
        async with conn.execute(
            "SELECT status FROM bookings WHERE booking_id = ? AND status IN ('CONFIRMED', 'CHECKED_IN')",
            (booking_id,),
        ) as cur:
            booking = await cur.fetchone()
        if not booking:
            raise HTTPException(status_code=404, detail="Active booking not found.")

        await conn.execute("UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = ?", (booking_id,))
        await conn.execute(
            """
            INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
            VALUES (?, ?, 'CANCELLED', ?)
            """,
            (booking_id, booking["status"], payload.reason),
        )
        await conn.commit()
        return {"message": f"Booking {booking_id} cancelled"}
    except HTTPException:
        await conn.rollback()
        raise
    except Exception as exc:
        await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        await conn.close()


@app.get("/api/insights")
async def get_insights():
    conn = await get_db()
    try:
        async with conn.execute("SELECT * FROM vw_library_utilization_report ORDER BY zone_id") as cur:
            util_rows = await cur.fetchall()
        async with conn.execute(
            "SELECT log_id, booking_id, old_status, new_status, remarks, changed_at FROM booking_audit_log ORDER BY log_id DESC LIMIT 15"
        ) as cur:
            audit_rows = await cur.fetchall()
        return {"utilization": [dict(r) for r in util_rows], "auditLogs": [dict(r) for r in audit_rows]}
    finally:
        await conn.close()


if PUBLIC_DIR.exists():
    @app.get("/")
    async def serve_index():
        return FileResponse(PUBLIC_DIR / "index.html")

    app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")