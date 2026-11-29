-- ============================================================================
-- K.R. MANGALAM UNIVERSITY CENTRAL LIBRARY - UNIFIED CAPSTONE SQL SCRIPT
-- File: library_db.sql
-- Database: krmu_library_db (MySQL 8.0+)
-- ============================================================================

DROP DATABASE IF EXISTS krmu_library_db;
CREATE DATABASE krmu_library_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE krmu_library_db;

-- ----------------------------------------------------------------------------
-- 1. CORE 3NF TABLES
-- ----------------------------------------------------------------------------
CREATE TABLE students (
    roll_no VARCHAR(15) PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    programme VARCHAR(80) NOT NULL,
    semester SMALLINT UNSIGNED NOT NULL DEFAULT 1 CHECK (semester BETWEEN 1 AND 10),
    email VARCHAR(120) NOT NULL UNIQUE,
    user_role ENUM('STUDENT', 'ADMIN') NOT NULL DEFAULT 'STUDENT',
    no_show_count INT UNSIGNED NOT NULL DEFAULT 0,
    is_blocked TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE zones (
    zone_id VARCHAR(20) PRIMARY KEY,
    zone_name VARCHAR(80) NOT NULL,
    floor_level VARCHAR(40) NOT NULL,
    noise_policy VARCHAR(120) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE seats (
    seat_id VARCHAR(10) PRIMARY KEY,
    zone_id VARCHAR(20) NOT NULL,
    seat_label VARCHAR(80) NOT NULL,
    capacity SMALLINT UNSIGNED NOT NULL DEFAULT 1 CHECK (capacity BETWEEN 1 AND 20),
    amenities VARCHAR(200) NOT NULL,
    is_operational TINYINT(1) NOT NULL DEFAULT 1,
    CONSTRAINT fk_seats_zone FOREIGN KEY (zone_id)
        REFERENCES zones(zone_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE time_slots (
    slot_id SMALLINT UNSIGNED PRIMARY KEY,
    slot_label VARCHAR(40) NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    CONSTRAINT chk_slot_times CHECK (end_time > start_time)
) ENGINE=InnoDB;

CREATE TABLE bookings (
    booking_id VARCHAR(15) PRIMARY KEY,
    roll_no VARCHAR(15) NOT NULL,
    seat_id VARCHAR(10) NOT NULL,
    slot_id SMALLINT UNSIGNED NOT NULL,
    booking_date DATE NOT NULL,
    group_size SMALLINT UNSIGNED NOT NULL DEFAULT 1 CHECK (group_size >= 1),
    checkin_pin CHAR(4) NOT NULL,
    status ENUM('CONFIRMED', 'CHECKED_IN', 'COMPLETED', 'CANCELLED', 'NO_SHOW')
        NOT NULL DEFAULT 'CONFIRMED',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_bookings_student FOREIGN KEY (roll_no)
        REFERENCES students(roll_no)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_seat FOREIGN KEY (seat_id)
        REFERENCES seats(seat_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_slot FOREIGN KEY (slot_id)
        REFERENCES time_slots(slot_id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB;

CREATE TABLE booking_audit_log (
    log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
    booking_id VARCHAR(15) NOT NULL,
    old_status VARCHAR(20) NULL,
    new_status VARCHAR(20) NOT NULL,
    changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    remarks VARCHAR(200) NULL
) ENGINE=InnoDB;

CREATE TABLE seat_maintenance_logs (
    maintenance_id INT AUTO_INCREMENT PRIMARY KEY,
    seat_id VARCHAR(10) NOT NULL,
    issue_type VARCHAR(80) NOT NULL,
    reported_by VARCHAR(15) NULL,
    status ENUM('OPEN', 'RESOLVED') NOT NULL DEFAULT 'OPEN',
    reported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP NULL DEFAULT NULL,
    CONSTRAINT fk_maint_seat FOREIGN KEY (seat_id)
        REFERENCES seats(seat_id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_maint_student FOREIGN KEY (reported_by)
        REFERENCES students(roll_no)
        ON UPDATE CASCADE ON DELETE SET NULL
) ENGINE=InnoDB;

-- ----------------------------------------------------------------------------
-- 2. TRIGGERS FOR BUSINESS LOGIC, CONFLICT PREVENTION & AUDIT LOGGING
-- ----------------------------------------------------------------------------
DELIMITER //

CREATE TRIGGER trg_before_booking_insert
BEFORE INSERT ON bookings
FOR EACH ROW
BEGIN
    DECLARE v_cap SMALLINT UNSIGNED;
    DECLARE v_op TINYINT(1);
    DECLARE v_blocked TINYINT(1);
    DECLARE v_seat_conflict INT DEFAULT 0;
    DECLARE v_student_conflict INT DEFAULT 0;

    SELECT capacity, is_operational
    INTO v_cap, v_op
    FROM seats
    WHERE seat_id = NEW.seat_id;

    IF v_op = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Seat is currently marked under maintenance.';
    END IF;

    IF NEW.group_size > v_cap THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Group size exceeds maximum seat/room capacity.';
    END IF;

    SELECT is_blocked
    INTO v_blocked
    FROM students
    WHERE roll_no = NEW.roll_no;

    IF v_blocked = 1 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Student account is temporarily blocked due to no-shows.';
    END IF;

    IF NEW.status IN ('CONFIRMED', 'CHECKED_IN') THEN
        SELECT COUNT(*) INTO v_seat_conflict
        FROM bookings
        WHERE seat_id = NEW.seat_id
          AND booking_date = NEW.booking_date
          AND slot_id = NEW.slot_id
          AND status IN ('CONFIRMED', 'CHECKED_IN');

        IF v_seat_conflict > 0 THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Seat is already reserved for this date and time slot.';
        END IF;

        SELECT COUNT(*) INTO v_student_conflict
        FROM bookings
        WHERE roll_no = NEW.roll_no
          AND booking_date = NEW.booking_date
          AND slot_id = NEW.slot_id
          AND status IN ('CONFIRMED', 'CHECKED_IN');

        IF v_student_conflict > 0 THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Student already has an active reservation in this time slot.';
        END IF;
    END IF;
END //

CREATE TRIGGER trg_after_booking_insert
AFTER INSERT ON bookings
FOR EACH ROW
BEGIN
    INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
    VALUES (NEW.booking_id, NULL, NEW.status, 'Booking created');
END //

CREATE TRIGGER trg_after_booking_update
AFTER UPDATE ON bookings
FOR EACH ROW
BEGIN
    IF OLD.status <> NEW.status THEN
        INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
        VALUES (NEW.booking_id, OLD.status, NEW.status, 'Status updated');

        IF NEW.status = 'NO_SHOW' THEN
            UPDATE students
            SET no_show_count = no_show_count + 1,
                is_blocked = CASE WHEN no_show_count + 1 >= 3 THEN 1 ELSE is_blocked END
            WHERE roll_no = NEW.roll_no;
        END IF;
    END IF;
END //

-- ----------------------------------------------------------------------------
-- 3. STORED PROCEDURES (CHECK-IN & ATOMIC RESCHEDULE)
-- ----------------------------------------------------------------------------
CREATE PROCEDURE sp_checkin_booking(
    IN p_booking_id VARCHAR(15),
    IN p_pin CHAR(4)
)
BEGIN
    DECLARE v_pin CHAR(4);
    DECLARE v_status VARCHAR(20);

    SELECT checkin_pin, status
    INTO v_pin, v_status
    FROM bookings
    WHERE booking_id = p_booking_id;

    IF v_pin IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Booking ID not found.';
    END IF;

    IF v_status <> 'CONFIRMED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Booking is not in CONFIRMED state.';
    END IF;

    IF v_pin <> p_pin THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Invalid 4-digit check-in PIN.';
    END IF;

    UPDATE bookings
    SET status = 'CHECKED_IN'
    WHERE booking_id = p_booking_id;
END //

CREATE PROCEDURE sp_reschedule_booking(
    IN p_booking_id VARCHAR(15),
    IN p_new_date DATE,
    IN p_new_slot_id SMALLINT UNSIGNED
)
BEGIN
    DECLARE v_seat_id VARCHAR(10);
    DECLARE v_roll_no VARCHAR(15);
    DECLARE v_status VARCHAR(20);
    DECLARE v_conflict INT DEFAULT 0;

    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;

    SELECT seat_id, roll_no, status
    INTO v_seat_id, v_roll_no, v_status
    FROM bookings
    WHERE booking_id = p_booking_id
    FOR UPDATE;

    IF v_status IS NULL THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Reschedule failed: Booking ID not found.';
    END IF;

    IF v_status <> 'CONFIRMED' THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Reschedule failed: Only CONFIRMED bookings can be moved.';
    END IF;

    SELECT COUNT(*) INTO v_conflict
    FROM bookings
    WHERE booking_date = p_new_date
      AND slot_id = p_new_slot_id
      AND status IN ('CONFIRMED', 'CHECKED_IN')
      AND (seat_id = v_seat_id OR roll_no = v_roll_no)
      AND booking_id <> p_booking_id
    FOR UPDATE;

    IF v_conflict > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Reschedule failed: Target date/slot conflicts with seat or student booking.';
    END IF;

    UPDATE bookings
    SET booking_date = p_new_date,
        slot_id = p_new_slot_id
    WHERE booking_id = p_booking_id;

    INSERT INTO booking_audit_log (booking_id, old_status, new_status, remarks)
    VALUES (
        p_booking_id,
        v_status,
        v_status,
        CONCAT('Rescheduled to ', p_new_date, ' Slot ', p_new_slot_id)
    );

    COMMIT;
END //

DELIMITER ;

-- ----------------------------------------------------------------------------
-- 4. SEED DATA (ZONES, SEATS, TIME SLOTS, 11 STUDENTS & 3 MONTHS BOOKINGS)
-- ----------------------------------------------------------------------------
INSERT INTO zones (zone_id, zone_name, floor_level, noise_policy) VALUES
('SILENT',  'Silent Reading Zone',    'Level 2 - Wing A', 'Strict silence; no discussions'),
('GROUP',   'Collaborative Rooms',    'Level 2 - Wing B', 'Moderate group discussion permitted'),
('DIGITAL', 'Digital & Coding Pods',  'Level 2 - Wing C', 'Quiet typing; headphones required');

INSERT INTO seats (seat_id, zone_id, seat_label, capacity, amenities) VALUES
('S1', 'SILENT',  'Carrel S1',        1, 'Power Outlet, Reading Lamp'),
('S2', 'SILENT',  'Carrel S2',        1, 'Power Outlet, Reading Lamp'),
('S3', 'SILENT',  'Carrel S3',        1, 'Power Outlet, Window View'),
('S4', 'SILENT',  'Carrel S4',        1, 'Power Outlet, Reading Lamp'),
('G1', 'GROUP',   'Discussion Pod G1',6, '65" Smart TV, Whiteboard, HDMI'),
('G2', 'GROUP',   'Discussion Pod G2',6, '65" Smart TV, Whiteboard, HDMI'),
('G3', 'GROUP',   'Discussion Pod G3',4, '43" Display, Glass Whiteboard'),
('G4', 'GROUP',   'Discussion Pod G4',4, '43" Display, Glass Whiteboard'),
('D1', 'DIGITAL', 'Coding Pod D1',    1, 'Dual 24" Monitors, 1Gbps LAN'),
('D2', 'DIGITAL', 'Coding Pod D2',    1, 'Dual 24" Monitors, 1Gbps LAN'),
('D3', 'DIGITAL', 'Coding Pod D3',    1, 'Dual 24" Monitors, 1Gbps LAN'),
('D4', 'DIGITAL', 'Coding Pod D4',    1, 'Dual 24" Monitors, 1Gbps LAN');

INSERT INTO time_slots (slot_id, slot_label, start_time, end_time) VALUES
(1, '09:00 AM - 12:00 PM', '09:00:00', '12:00:00'),
(2, '12:00 PM - 03:00 PM', '12:00:00', '15:00:00'),
(3, '03:00 PM - 06:00 PM', '15:00:00', '18:00:00'),
(4, '06:00 PM - 09:00 PM', '18:00:00', '21:00:00');

INSERT INTO students (roll_no, full_name, programme, semester, email, user_role) VALUES
('2501730349', 'Nikhil Kumar Sharma', 'B.Tech CSE (AI & ML)',  3, '2501730349.nikhil@krmu.edu.in',  'ADMIN'),
('2501730312', 'Aarav Verma',         'B.Tech CSE (AI & ML)',  3, '2501730312.aarav@krmu.edu.in',   'STUDENT'),
('2501730388', 'Priya Nair',          'B.Tech CSE (Core)',     3, '2501730388.priya@krmu.edu.in',   'STUDENT'),
('2501730301', 'Riya Malhotra',       'B.Tech CSE (AI & ML)',  3, '2501730301.riya@krmu.edu.in',    'STUDENT'),
('2501730305', 'Kabir Singh',         'B.Tech CSE (Data Sci)', 3, '2501730305.kabir@krmu.edu.in',   'STUDENT'),
('2501730319', 'Sneha Gupta',         'BCA (Hons)',            3, '2501730319.sneha@krmu.edu.in',   'STUDENT'),
('2501730324', 'Aditya Joshi',        'B.Tech CSE (Cyber)',    3, '2501730324.aditya@krmu.edu.in',  'STUDENT'),
('2501730337', 'Ananya Roy',          'B.Tech CSE (AI & ML)',  3, '2501730337.ananya@krmu.edu.in',  'STUDENT'),
('2501730342', 'Devansh Khanna',      'B.Tech CSE (Core)',     3, '2501730342.devansh@krmu.edu.in', 'STUDENT'),
('2501730356', 'Meera Iyer',          'B.Tech CSE (AI & ML)',  3, '2501730356.meera@krmu.edu.in',   'STUDENT'),
('2501730363', 'Rohan Bansal',        'BBA LLB',               5, '2501730363.rohan@krmu.edu.in',   'STUDENT');

-- Bookings across 3 months: September, October, and November 2026
INSERT INTO bookings (booking_id, roll_no, seat_id, slot_id, booking_date, group_size, checkin_pin, status) VALUES
('KRMU-901001', '2501730349', 'D1', 1, '2026-09-10', 1, '1101', 'COMPLETED'),
('KRMU-901002', '2501730312', 'G1', 2, '2026-09-14', 4, '1102', 'COMPLETED'),
('KRMU-901003', '2501730388', 'S1', 3, '2026-09-21', 1, '1103', 'COMPLETED'),
('KRMU-901004', '2501730301', 'D2', 2, '2026-09-25', 1, '1104', 'NO_SHOW'),
('KRMU-902001', '2501730305', 'G2', 1, '2026-10-05', 5, '2201', 'COMPLETED'),
('KRMU-902002', '2501730319', 'S2', 2, '2026-10-12', 1, '2202', 'COMPLETED'),
('KRMU-902003', '2501730324', 'D4', 4, '2026-10-18', 1, '2203', 'CANCELLED'),
('KRMU-902004', '2501730337', 'G3', 3, '2026-10-24', 3, '2204', 'COMPLETED'),
('KRMU-903001', '2501730342', 'S3', 1, '2026-11-08', 1, '3301', 'COMPLETED'),
('KRMU-903002', '2501730356', 'G4', 2, '2026-11-15', 4, '3302', 'CHECKED_IN'),
('KRMU-903003', '2501730363', 'S4', 3, '2026-11-22', 1, '3303', 'CONFIRMED');

-- ----------------------------------------------------------------------------
-- 5. REPORTING VIEWS & COMPOSITE INDEXES
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_library_utilization_report AS
SELECT
    z.zone_id,
    z.zone_name,
    COUNT(DISTINCT s.seat_id) AS total_seats,
    COUNT(b.booking_id) AS total_bookings,
    SUM(CASE WHEN b.status IN ('CHECKED_IN', 'COMPLETED') THEN 1 ELSE 0 END) AS checked_in_count,
    SUM(CASE WHEN b.status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled_count
FROM zones z
LEFT JOIN seats s ON z.zone_id = s.zone_id
LEFT JOIN bookings b ON s.seat_id = b.seat_id
GROUP BY z.zone_id, z.zone_name;

CREATE OR REPLACE VIEW vw_student_own_bookings AS
SELECT
    b.booking_id,
    b.roll_no,
    s.full_name,
    b.seat_id,
    st.seat_label,
    b.booking_date,
    t.slot_label,
    b.group_size,
    b.status
FROM bookings b
JOIN students s ON b.roll_no = s.roll_no
JOIN seats st ON b.seat_id = st.seat_id
JOIN time_slots t ON b.slot_id = t.slot_id;

-- Before vs After Index Benchmark
EXPLAIN SELECT seat_id, status
FROM bookings
WHERE booking_date = '2026-11-29' AND slot_id = 2 AND status IN ('CONFIRMED', 'CHECKED_IN');

CREATE INDEX idx_bookings_date_slot_status
    ON bookings (booking_date, slot_id, status);

CREATE INDEX idx_bookings_roll_status
    ON bookings (roll_no, status);

EXPLAIN SELECT seat_id, status
FROM bookings
WHERE booking_date = '2026-11-29' AND slot_id = 2 AND status IN ('CONFIRMED', 'CHECKED_IN');

-- ----------------------------------------------------------------------------
-- 6. ANALYTICAL QUERIES (MONTHLY SUMMARY + CTE DEMAND RANKING)
-- ----------------------------------------------------------------------------
SELECT
    DATE_FORMAT(booking_date, '%Y-%m') AS month_year,
    COUNT(*) AS total_reservations,
    SUM(status IN ('COMPLETED', 'CHECKED_IN')) AS attended_count,
    SUM(status = 'NO_SHOW') AS no_shows,
    SUM(status = 'CANCELLED') AS cancellations
FROM bookings
GROUP BY DATE_FORMAT(booking_date, '%Y-%m')
ORDER BY month_year;

WITH slot_demand AS (
    SELECT
        t.slot_label,
        COUNT(b.booking_id) AS reservations_count,
        RANK() OVER (ORDER BY COUNT(b.booking_id) DESC) AS demand_rank
    FROM time_slots t
    LEFT JOIN bookings b ON t.slot_id = b.slot_id AND b.status <> 'CANCELLED'
    GROUP BY t.slot_id, t.slot_label
)
SELECT * FROM slot_demand;