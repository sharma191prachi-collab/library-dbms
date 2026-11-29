# K.R. Mangalam University Central Library — Seat & Study-Room Booking System

A full-stack DBMS Capstone application for **K.R. Mangalam University (Level 2, Sohna Road Campus)** built with **MySQL 8.0**, **Node.js / Express**, and **HTML / CSS / JavaScript**.

---

## Table of Contents
1. [Project Overview](#1-project-overview)
2. [Database Architecture (3NF)](#2-database-architecture-3nf)
3. [Folder Structure](#3-folder-structure)
4. [Prerequisites](#4-prerequisites)
5. [Step-by-Step Setup & Installation](#5-step-by-step-setup--installation)
6. [Login Credentials & Demo Flow](#6-login-credentials--demo-flow)
7. [REST API Reference](#7-rest-api-reference)
8. [Pushing to GitHub (Excluding `node_modules`)](#8-pushing-to-github-excluding-node_modules)
9. [Troubleshooting](#9-troubleshooting)
10. [Author](#10-author)

---

## 1. Project Overview

This system automates seat, carrel, coding pod, and collaborative study-room reservations for Level 2 of the KRMU Central Library while enforcing relational integrity, concurrency safety, and audit logging directly inside MySQL 8.0:

- **Interactive Floor Map:** Real-time availability across 12 spaces in three zones (`SILENT`, `GROUP`, `DIGITAL`) with keyword search (by seat ID or amenity), zone filtering, and an **Available Only** toggle.
- **Credential-Based Student Portal:** Boot sequence animation followed by a Roll Number login gate (`Student ID = Roll Number`, `Password = Last 3 digits of Roll Number`).
- **Digital Booking Pass & PIN Check-In:** Generates a unique `KRMU-XXXXXX` Booking ID and 4-digit check-in PIN with a printable digital pass and stored-procedure check-in (`sp_checkin_booking`).
- **Dedicated Cancellation Section:** Releases active bookings back to the floor map immediately while recording the selected cancellation reason inside `booking_audit_log`.
- **Live DBMS Insights Modal:** Displays real-time output from the SQL reporting view (`vw_library_utilization_report`) and trigger-populated audit trail (`booking_audit_log`) inside the UI.
- **Light & Dark Theme Support:** Built-in theme switcher in the sticky navigation bar.

---

## 2. Database Architecture (3NF)

- **Tables (7):**
  - `students` — Student roll number (PK), name, programme, semester, unique email, `user_role` (`STUDENT` / `ADMIN`), `no_show_count`, and `is_blocked`.
  - `zones` — Library wings (`SILENT`, `GROUP`, `DIGITAL`), floor levels, and noise policies.
  - `seats` — Space ID (`S1`–`S4`, `G1`–`G4`, `D1`–`D4`), zone FK, label, max capacity (`CHECK 1..20`), amenities, and operational status.
  - `time_slots` — Four daily 3-hour slots (`09:00 AM` to `09:00 PM`) with `CHECK (end_time > start_time)`.
  - `bookings` — Reservations linking student, seat, and time slot with booking date, group size, 4-digit PIN, and status (`CONFIRMED`, `CHECKED_IN`, `COMPLETED`, `CANCELLED`, `NO_SHOW`).
  - `booking_audit_log` — Immutable status-transition log populated automatically by triggers.
  - `seat_maintenance_logs` — Hardware/seat maintenance issue tracking linked to `seats` and `students`.
- **Triggers (3):**
  - `trg_before_booking_insert` — Blocks non-operational seats, group sizes exceeding room capacity, blocked students, and double-bookings on the same seat/slot or student/slot.
  - `trg_after_booking_insert` — Logs new reservations to `booking_audit_log`.
  - `trg_after_booking_update` — Logs status transitions and auto-blocks student accounts at 3 `NO_SHOW` occurrences.
- **Stored Procedures (2):**
  - `sp_checkin_booking(p_booking_id, p_pin)` — Verifies PIN and updates status from `CONFIRMED` to `CHECKED_IN`.
  - `sp_reschedule_booking(p_booking_id, p_new_date, p_new_slot_id)` — Moves an active booking atomically using `START TRANSACTION`, `FOR UPDATE` row locking, and `ROLLBACK` on conflict.
- **Views & Indexes:**
  - `vw_library_utilization_report` & `vw_student_own_bookings`
  - Composite indexes: `idx_bookings_date_slot_status` and `idx_bookings_roll_status`

---

## 3. Folder Structure

```text
krmu-library-dbms/
├── library_db.sql        # Unified MySQL schema, triggers, procedures, views, indexes & seed data
├── server.js             # Node.js + Express REST API connected to MySQL via mysql2
├── package.json          # Project metadata, scripts, and dependencies
├── node_modules/         # Installed npm packages (ignored in Git via .gitignore)
├── .gitignore            # Excludes node_modules/, .env, and log files
├── README.md             # Project documentation and setup guide
└── public/
    ├── index.html        # Portal UI, login gate, floor map, cancellation section & modals
    ├── style.css         # Responsive KRMU maroon/gold theme with light & dark mode
    └── app.js            # Frontend state, search/filter, API calls & pass/insights modals

    4. Prerequisites
MySQL Server 8.0+ and MySQL Workbench

Node.js (v18 or higher) and npm (check with node -v and npm -v)

5. Step-by-Step Setup & Installation
Step 1: Load the Database in MySQL Workbench
Start your local MySQL 8.0 service (127.0.0.1:3306).

Open MySQL Workbench, open library_db.sql, and execute the entire script (Ctrl + Shift + Enter).

Verify in Action Output that krmu_library_db is created with all 7 tables, triggers, stored procedures, views, indexes, and 3 months of sample bookings.

Step 2: Set Your MySQL Password in server.js
Open server.js in VS Code.

Update password in mysql.createPool(...) to match your local MySQL root

{
    const pool = mysql.createPool({
  host: '127.0.0.1',
  port: 3306,
  user: 'root',
  password: 'YOUR_MYSQL_ROOT_PASSWORD',
  database: 'krmu_library_db',
  waitForConnections: true,
  connectionLimit: 10
});
}


Step 3: Initialize Node & Install node_modules
Open the integrated terminal in VS Code (Ctrl + **) inside the krmu-library-dbms` directory.

If package.json is already present, install node_modules with:

Bash
npm install
If you are initializing from scratch without package.json, run:

Bash
npm init -y
npm install express mysql2
Confirm package.json includes the start script:

JSON
{
  "name": "krmu-library-dbms",
  "version": "1.0.0",
  "main": "server.js",
  "scripts": {
    "start": "node server.js"
  },
  "dependencies": {
    "express": "^4.19.2",
    "mysql2": "^3.11.0"
  }
}


Step 4: Start the Server & Open the App
Run the Express backend:

Bash
npm start
Confirm the terminal prints:

Plaintext
KRMU Library DBMS Server running at http://localhost:3000
Open http://localhost:3000 in your browser (press Ctrl + Shift + R to hard-refresh).



6. Login Credentials & Demo Flow
Default Student ID (Roll Number): 2501730349

Password (Last 3 Digits of Roll No): 349 (or click Auto-Fill Last 3 Digits)

Any Roll Number of at least 3 characters is supported; its password is always the last 3 digits of that Roll Number.
