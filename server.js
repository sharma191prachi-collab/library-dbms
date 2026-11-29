const express = require('express');
const path = require('path');
const mysql = require('mysql2/promise');

const app = express();
const PORT = 3000;

app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));

const pool = mysql.createPool({
  host: '127.0.0.1',
  port: 3306,
  user: 'root',
  password: '(your_mysql_password)',
  database: 'krmu_library_db',
  waitForConnections: true,
  connectionLimit: 10
});

// 1. Get all seats with availability for a given date & slot
app.get('/api/seats', async (req, res) => {
  const { date, slot_id } = req.query;
  try {
    const [rows] = await pool.query(
      `SELECT
         s.seat_id,
         s.zone_id,
         z.zone_name,
         s.seat_label,
         s.capacity,
         s.amenities,
         s.is_operational,
         b.booking_id,
         b.roll_no AS booked_by,
         b.status AS booking_status
       FROM seats s
       JOIN zones z ON s.zone_id = z.zone_id
       LEFT JOIN bookings b
         ON s.seat_id = b.seat_id
        AND b.booking_date = ?
        AND b.slot_id = ?
        AND b.status IN ('CONFIRMED', 'CHECKED_IN')
       ORDER BY s.seat_id`,
      [date, Number(slot_id)]
    );
    res.json(rows);
  } catch (err) {
    res.status(500).json({ error: err.sqlMessage || err.message });
  }
});

// 2. Get bookings for a student roll number
app.get('/api/bookings/:roll_no', async (req, res) => {
  try {
    const [rows] = await pool.query(
      `SELECT
         b.booking_id,
         b.roll_no,
         b.seat_id,
         s.seat_label,
         b.slot_id,
         t.slot_label,
         b.booking_date,
         b.group_size,
         b.checkin_pin,
         b.status
       FROM bookings b
       JOIN seats s ON b.seat_id = s.seat_id
       JOIN time_slots t ON b.slot_id = t.slot_id
       WHERE b.roll_no = ?
       ORDER BY b.booking_date DESC, b.slot_id ASC`,
      [req.params.roll_no]
    );
    res.json(rows);
  } catch (err) {
    res.status(500).json({ error: err.sqlMessage || err.message });
  }
});

// 3. Create a booking
app.post('/api/bookings', async (req, res) => {
  const { roll_no, full_name, programme, seat_id, slot_id, booking_date, group_size } = req.body;
  try {
    await pool.query(
      `INSERT IGNORE INTO students (roll_no, full_name, programme, semester, email)
       VALUES (?, ?, ?, 3, ?)`,
      [
        roll_no,
        full_name || 'KRMU Student',
        programme || 'B.Tech CSE',
        `${roll_no.toLowerCase()}@krmu.edu.in`
      ]
    );

    const bookingId = `KRMU-${Math.floor(100000 + Math.random() * 900000)}`;
    const checkinPin = String(Math.floor(1000 + Math.random() * 9000));

    await pool.query(
      `INSERT INTO bookings
         (booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status)
       VALUES (?, ?, ?, ?, ?, ?, ?, 'CONFIRMED')`,
      [bookingId, roll_no, seat_id, Number(slot_id), booking_date, Number(group_size || 1), checkinPin]
    );

    res.status(201).json({ booking_id: bookingId, checkin_pin: checkinPin });
  } catch (err) {
    res.status(400).json({ error: err.sqlMessage || err.message });
  }
});

// 4. Check in using stored procedure sp_checkin_booking
app.post('/api/bookings/checkin', async (req, res) => {
  const { booking_id, pin } = req.body;
  try {
    await pool.query('CALL sp_checkin_booking(?, ?)', [booking_id, pin]);
    res.json({ message: `Checked in ${booking_id} successfully!` });
  } catch (err) {
    res.status(400).json({ error: err.sqlMessage || err.message });
  }
});

// 5. Cancel an active booking (CONFIRMED or CHECKED_IN) & record reason in audit log
app.patch('/api/bookings/:booking_id/cancel', async (req, res) => {
  const bookingId = req.params.booking_id.trim().toUpperCase();
  const reason = (req.body && req.body.reason) ? req.body.reason.trim() : 'Cancelled by student';

  try {
    const [result] = await pool.query(
      `UPDATE bookings
       SET status = 'CANCELLED'
       WHERE booking_id = ?
         AND status IN ('CONFIRMED', 'CHECKED_IN')`,
      [bookingId]
    );

    if (result.affectedRows === 0) {
      return res.status(404).json({
        error: `No active booking found for ID "${bookingId}" (it may already be cancelled or invalid).`
      });
    }

    await pool.query(
      `UPDATE booking_audit_log
       SET remarks = ?
       WHERE booking_id = ? AND new_status = 'CANCELLED'
       ORDER BY log_id DESC
       LIMIT 1`,
      [`Cancelled: ${reason}`, bookingId]
    );

    res.json({ message: `Booking ${bookingId} cancelled and seat released!` });
  } catch (err) {
    res.status(400).json({ error: err.sqlMessage || err.message });
  }
});

// 6. Read-only DBMS Capstone Insights (View + Audit Log)
app.get('/api/insights', async (req, res) => {
  try {
    const [utilization] = await pool.query(
      `SELECT * FROM vw_library_utilization_report ORDER BY zone_id`
    );
    const [auditLogs] = await pool.query(
      `SELECT log_id, booking_id, old_status, new_status, changed_at, remarks
       FROM booking_audit_log
       ORDER BY log_id DESC
       LIMIT 15`
    );
    res.json({ utilization, auditLogs });
  } catch (err) {
    res.status(500).json({ error: err.sqlMessage || err.message });
  }
});

app.listen(PORT, () => {
  console.log(`KRMU Library DBMS Server running at http://localhost:${PORT}`);
});