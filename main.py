import os
import random
import ssl
import string
from contextlib import asynccontextmanager
from typing import Optional

import aiomysql
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


def get_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    return ctx


async def get_db_connection():
    use_ssl = os.getenv("DB_SSL", "true").lower() in ("1", "true", "yes")
    kwargs = {
        "host": os.getenv("DB_HOST", "gateway01.ap-southeast-1.prod.aws.tidbcloud.com"),
        "port": int(os.getenv("DB_PORT", "4000")),
        "user": os.getenv("DB_USER", "4AsxcpnXPbTPhZR.root"),
        "password": os.getenv("DB_PASSWORD", ""),
        "db": os.getenv("DB_NAME", "krmu_library_db"),
        "autocommit": False,
        "cursorclass": aiomysql.DictCursor,
    }
    if use_ssl:
        kwargs["ssl"] = get_ssl_context()
    return await aiomysql.connect(**kwargs)


async def init_and_seed_database():
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS zones (
                    zone_id VARCHAR(20) PRIMARY KEY,
                    zone_name VARCHAR(100) NOT NULL,
                    description VARCHAR(255)
                )
            """)
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS time_slots (
                    slot_id INT PRIMARY KEY,
                    slot_label VARCHAR(50) NOT NULL,
                    start_time TIME NOT NULL,
                    end_time TIME NOT NULL
                )
            """)
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS seats (
                    seat_id VARCHAR(10) PRIMARY KEY,
                    zone_id VARCHAR(20) NOT NULL,
                    seat_label VARCHAR(80) NOT NULL,
                    capacity INT NOT NULL DEFAULT 1,
                    amenities VARCHAR(255),
                    is_operational TINYINT(1) NOT NULL DEFAULT 1,
                    FOREIGN KEY (zone_id) REFERENCES zones(zone_id)
                )
            """)
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS students (
                    roll_no VARCHAR(20) PRIMARY KEY,
                    full_name VARCHAR(100) NOT NULL,
                    programme VARCHAR(100) NOT NULL,
                    semester INT NOT NULL DEFAULT 3,
                    email VARCHAR(120),
                    user_role VARCHAR(20) NOT NULL DEFAULT 'STUDENT'
                )
            """)
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS bookings (
                    booking_id VARCHAR(20) PRIMARY KEY,
                    roll_no VARCHAR(20) NOT NULL,
                    seat_id VARCHAR(10) NOT NULL,
                    slot_id INT NOT NULL,
                    booking_date DATE NOT NULL,
                    group_size INT NOT NULL DEFAULT 1,
                    checkin_pin VARCHAR(10) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'CONFIRMED',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (roll_no) REFERENCES students(roll_no),
                    FOREIGN KEY (seat_id) REFERENCES seats(seat_id),
                    FOREIGN KEY (slot_id) REFERENCES time_slots(slot_id)
                )
            """)
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS booking_audit_log (
                    log_id INT AUTO_INCREMENT PRIMARY KEY,
                    booking_id VARCHAR(20) NOT NULL,
                    old_status VARCHAR(20),
                    new_status VARCHAR(20) NOT NULL,
                    remarks VARCHAR(255),
                    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            await cur.execute("""
                INSERT IGNORE INTO zones (zone_id, zone_name, description) VALUES
                  ('SILENT', 'Silent Reading Zone', 'Individual study carrels for focused reading'),
                  ('GROUP', 'Collaborative Rooms', 'Group discussion rooms with displays and whiteboards'),
                  ('DIGITAL', 'Digital & Coding Pods', 'Workstations with dual monitors and high-speed LAN')
            """)
            await cur.execute("""
                INSERT IGNORE INTO time_slots (slot_id, slot_label, start_time, end_time) VALUES
                  (1, '09:00 AM - 12:00 PM', '09:00:00', '12:00:00'),
                  (2, '12:00 PM - 03:00 PM', '12:00:00', '15:00:00'),
                  (3, '03:00 PM - 06:00 PM', '15:00:00', '18:00:00'),
                  (4, '06:00 PM - 09:00 PM', '18:00:00', '21:00:00')
            """)
            await cur.execute("""
                INSERT IGNORE INTO seats (seat_id, zone_id, seat_label, capacity, amenities, is_operational) VALUES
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
                  ('D4', 'DIGITAL', 'Coding Pod D4', 1, 'Dual 24" Monitors, 1Gbps LAN', 1)
            """)
            await cur.execute("""
                INSERT IGNORE INTO students (roll_no, full_name, programme, semester, email, user_role) VALUES
                  ('2501730453', 'Prachi Sharma', 'B.Tech CSE (AI & ML)', 3, '2501730453@krmu.edu.in', 'STUDENT')
            """)
            await cur.execute("""
                INSERT IGNORE INTO bookings (
                    booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status
                ) VALUES (
                    'KRMU-901001', '2501730453', 'D1', 1, CURDATE(), 1, '4530', 'CONFIRMED'
                )
            """)
            await cur.execute("""
                INSERT IGNORE INTO booking_audit_log (booking_id, old_status, new_status, remarks) VALUES
                  ('KRMU-901001', NULL, 'CONFIRMED', 'Initial seed reservation for Prachi Sharma')
            """)
            await cur.execute("""
                CREATE OR REPLACE VIEW vw_library_utilization_report AS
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
                GROUP BY z.zone_id, z.zone_name
            """)
            await conn.commit()
    except Exception as exc:
        if conn:
            await conn.rollback()
        print(f"Database init warning: {exc}")
    finally:
        if conn:
            conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_and_seed_database()
    yield


app = FastAPI(title="KRMU Central Library Seat Reservation API", lifespan=lifespan)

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
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(*) AS seats FROM seats")
            seat_row = await cur.fetchone()
        return {"status": "online", "database": "connected", "seats": seat_row["seats"]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.get("/api/seats")
async def get_seats(date: str = Query(...), slot_id: int = Query(..., ge=1)):
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                """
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
                """,
                (date, slot_id),
            )
            return await cur.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.get("/api/bookings/{roll_no}")
async def get_bookings_by_roll(roll_no: str):
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                """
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
                WHERE b.roll_no = %s
                ORDER BY b.created_at DESC
                """,
                (roll_no,),
            )
            return await cur.fetchall()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.post("/api/bookings", status_code=201)
async def create_booking(payload: BookingCreate):
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT capacity, is_operational FROM seats WHERE seat_id = %s",
                (payload.seat_id,),
            )
            seat = await cur.fetchone()
            if not seat:
                raise HTTPException(status_code=404, detail="Seat not found.")
            if not seat["is_operational"]:
                raise HTTPException(status_code=400, detail="Seat is under maintenance.")
            if payload.group_size > seat["capacity"]:
                raise HTTPException(status_code=400, detail="Group size exceeds seat capacity.")

            await cur.execute(
                """
                SELECT booking_id FROM bookings
                WHERE seat_id = %s AND booking_date = %s AND slot_id = %s
                  AND status IN ('CONFIRMED', 'CHECKED_IN')
                """,
                (payload.seat_id, payload.booking_date, payload.slot_id),
            )
            if await cur.fetchone():
                raise HTTPException(status_code=400, detail="Seat already booked for this date and slot.")

            await cur.execute(
                """
                INSERT INTO students (roll_no, full_name, programme, semester, email, user_role)
                VALUES (%s, %s, %s, 3, %s, 'STUDENT')
                ON DUPLICATE KEY UPDATE full_name = VALUES(full_name), programme = VALUES(programme)
                """,
                (payload.roll_no, payload.full_name, payload.programme, f"{payload.roll_no.lower()}@krmu.edu.in"),
            )

            booking_id = "KRMU-" + "".join(random.choices(string.digits, k=6))
            pin = "".join(random.choices(string.digits, k=4))

            await cur.execute(
                """
                INSERT INTO bookings (
                    booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'CONFIRMED')
                """,
                (booking_id, payload.roll_no, payload.seat_id, payload.slot_id, payload.booking_date, payload.group_size, pin),
            )
            await cur.execute(
                """
                INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
                VALUES (%s, NULL, 'CONFIRMED', 'Booking created via FastAPI')
                """,
                (booking_id,),
            )
            await conn.commit()
            return {"message": "Booking confirmed", "booking_id": booking_id, "checkin_pin": pin}
    except HTTPException:
        if conn:
            await conn.rollback()
        raise
    except Exception as exc:
        if conn:
            await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.post("/api/bookings/checkin")
async def checkin_booking(payload: CheckInRequest):
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute("SELECT checkin_pin, status FROM bookings WHERE booking_id = %s", (payload.booking_id,))
            booking = await cur.fetchone()
            if not booking:
                raise HTTPException(status_code=404, detail="Booking not found.")
            if booking["status"] != "CONFIRMED":
                raise HTTPException(status_code=400, detail="Booking is not in CONFIRMED state.")
            if booking["checkin_pin"] != payload.pin:
                raise HTTPException(status_code=400, detail="Invalid PIN.")

            await cur.execute("UPDATE bookings SET status = 'CHECKED_IN' WHERE booking_id = %s", (payload.booking_id,))
            await cur.execute(
                """
                INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
                VALUES (%s, 'CONFIRMED', 'CHECKED_IN', 'Checked in via PIN')
                """,
                (payload.booking_id,),
            )
            await conn.commit()
            return {"message": "Checked in successfully"}
    except HTTPException:
        if conn:
            await conn.rollback()
        raise
    except Exception as exc:
        if conn:
            await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.patch("/api/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str, payload: CancelRequest):
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT status FROM bookings WHERE booking_id = %s AND status IN ('CONFIRMED', 'CHECKED_IN')",
                (booking_id,),
            )
            booking = await cur.fetchone()
            if not booking:
                raise HTTPException(status_code=404, detail="Active booking not found.")

            await cur.execute("UPDATE bookings SET status = 'CANCELLED' WHERE booking_id = %s", (booking_id,))
            await cur.execute(
                """
                INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
                VALUES (%s, %s, 'CANCELLED', %s)
                """,
                (booking_id, booking["status"], payload.reason),
            )
            await conn.commit()
            return {"message": f"Booking {booking_id} cancelled"}
    except HTTPException:
        if conn:
            await conn.rollback()
        raise
    except Exception as exc:
        if conn:
            await conn.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()


@app.get("/api/insights")
async def get_insights():
    conn = None
    try:
        conn = await get_db_connection()
        async with conn.cursor() as cur:
            await cur.execute("SELECT * FROM vw_library_utilization_report ORDER BY zone_id")
            utilization = await cur.fetchall()
            await cur.execute(
                "SELECT log_id, booking_id, old_status, new_status, remarks, changed_at FROM booking_audit_log ORDER BY log_id DESC LIMIT 15"
            )
            audit_logs = await cur.fetchall()
            return {"utilization": utilization, "auditLogs": audit_logs}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        if conn:
            conn.close()