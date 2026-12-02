import os
import random
import string
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import aiomysql
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "db": os.getenv("DB_NAME", "krmu_library_db"),
    "autocommit": True,
}

pool: Optional[aiomysql.Pool] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global pool
    pool = await aiomysql.create_pool(
        minsize=1,
        maxsize=5,
        cursorclass=aiomysql.DictCursor,
        **DB_CONFIG,
    )
    try:
        yield
    finally:
        if pool is not None:
            pool.close()
            await pool.wait_closed()


app = FastAPI(title="Library Seat Booking API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class BookingCreate(BaseModel):
    roll_no: str = Field(..., min_length=3, max_length=15)
    full_name: str = Field(default="Prachi Sharma", min_length=1, max_length=100)
    programme: str = Field(default="B.Tech CSE (AI & ML)", min_length=1, max_length=80)
    seat_id: str = Field(..., min_length=1, max_length=10)
    slot_id: int = Field(..., ge=1)
    booking_date: str = Field(..., min_length=10, max_length=10)
    group_size: int = Field(default=1, ge=1, le=20)


class CheckInRequest(BaseModel):
    booking_id: str = Field(..., min_length=1, max_length=15)
    pin: str = Field(..., min_length=4, max_length=4)


class CancelRequest(BaseModel):
    reason: Optional[str] = Field(default="Cancelled by student", max_length=200)


def generate_booking_id() -> str:
    digits = "".join(random.choices(string.digits, k=6))
    return f"BK-{digits}"


def generate_pin() -> str:
    return "".join(random.choices(string.digits, k=4))


async def get_conn():
    if pool is None:
        raise HTTPException(status_code=503, detail="Database pool not initialized")
    return await pool.acquire()


@app.get("/api/seats")
async def get_seats(
    date: str = Query(...),
    slot_id: int = Query(..., ge=1),
):
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            sql = """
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
                   AND b.booking_date = %s
                   AND b.slot_id = %s
                   AND b.status IN ('CONFIRMED', 'CHECKED_IN')
                ORDER BY s.seat_id
            """
            await cur.execute(sql, (date, slot_id))
            return await cur.fetchall()
    finally:
        pool.release(conn)


@app.get("/api/bookings/{roll_no}")
async def get_bookings_by_roll(roll_no: str):
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            sql = """
                SELECT
                    b.booking_id,
                    b.roll_no,
                    st.full_name,
                    b.seat_id,
                    s.seat_label,
                    b.slot_id,
                    t.slot_label,
                    b.booking_date,
                    b.group_size,
                    b.checkin_pin,
                    b.status,
                    b.created_at
                FROM bookings b
                JOIN seats s ON b.seat_id = s.seat_id
                JOIN time_slots t ON b.slot_id = t.slot_id
                LEFT JOIN students st ON b.roll_no = st.roll_no
                WHERE b.roll_no = %s
                ORDER BY b.created_at DESC
            """
            await cur.execute(sql, (roll_no,))
            return await cur.fetchall()
    finally:
        pool.release(conn)


@app.post("/api/bookings", status_code=201)
async def create_booking(payload: BookingCreate):
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            email_val = f"{payload.roll_no.lower()}@student.local"
            await cur.execute(
                """
                INSERT IGNORE INTO students (roll_no, full_name, programme, semester, email)
                VALUES (%s, %s, %s, 3, %s)
                """,
                (payload.roll_no, payload.full_name, payload.programme, email_val),
            )

            booking_id = generate_booking_id()
            pin = generate_pin()

            await cur.execute(
                """
                INSERT INTO bookings
                    (booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'CONFIRMED')
                """,
                (
                    booking_id,
                    payload.roll_no,
                    payload.seat_id,
                    payload.slot_id,
                    payload.booking_date,
                    payload.group_size,
                    pin,
                ),
            )

            return {
                "message": "Booking confirmed",
                "booking_id": booking_id,
                "checkin_pin": pin,
            }
    except aiomysql.Error as exc:
        msg = exc.args[1] if len(exc.args) > 1 else str(exc)
        raise HTTPException(status_code=400, detail=msg)
    finally:
        pool.release(conn)


@app.post("/api/bookings/checkin")
async def checkin_booking(payload: CheckInRequest):
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            await cur.callproc("sp_checkin_booking", (payload.booking_id, payload.pin))
            return {"message": "Checked in successfully"}
    except aiomysql.Error as exc:
        msg = exc.args[1] if len(exc.args) > 1 else str(exc)
        raise HTTPException(status_code=400, detail=msg)
    finally:
        pool.release(conn)


@app.patch("/api/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, payload: CancelRequest):
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                UPDATE bookings
                SET status = 'CANCELLED'
                WHERE booking_id = %s AND status IN ('CONFIRMED', 'CHECKED_IN')
                """,
                (booking_id,),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=404,
                    detail="Active booking not found or already cancelled",
                )

            await cur.execute(
                """
                UPDATE booking_audit_log
                SET remarks = %s
                WHERE booking_id = %s AND new_status = 'CANCELLED'
                ORDER BY log_id DESC
                LIMIT 1
                """,
                (payload.reason, booking_id),
            )

            return {"message": f"Booking {booking_id} cancelled and seat released"}
    except HTTPException:
        raise
    except aiomysql.Error as exc:
        msg = exc.args[1] if len(exc.args) > 1 else str(exc)
        raise HTTPException(status_code=400, detail=msg)
    finally:
        pool.release(conn)


@app.get("/api/insights")
async def get_insights():
    conn = await get_conn()
    try:
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM vw_library_utilization_report")
            utilization = await cur.fetchall()

            await cur.execute(
                """
                SELECT log_id, booking_id, old_status, new_status, remarks, changed_at
                FROM booking_audit_log
                ORDER BY log_id DESC
                LIMIT 15
                """
            )
            audit_logs = await cur.fetchall()

            return {"utilization": utilization, "auditLogs": audit_logs}
    finally:
        pool.release(conn)


# Mount static frontend after all /api routes so API paths take precedence
public_dir = Path(__file__).resolve().parent / "public"
if public_dir.exists():
    app.mount("/", StaticFiles(directory=public_dir, html=True), name="frontend")