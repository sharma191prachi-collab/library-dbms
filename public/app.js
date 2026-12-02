const API_BASE = '/api';
let selectedSeat = null;
let cachedSeats = [];

// Elements
const rollNoEl = document.getElementById('rollNo');
const fullNameEl = document.getElementById('fullName');
const programmeEl = document.getElementById('programme');
const dateEl = document.getElementById('bookingDate');
const slotEl = document.getElementById('slotId');
const zoneEl = document.getElementById('zoneFilter');
const searchEl = document.getElementById('seatSearch');
const availableOnlyEl = document.getElementById('availableOnlyToggle');
const seatGridEl = document.getElementById('seatGrid');
const bookingsListEl = document.getElementById('myBookingsList');
const dbStatusEl = document.getElementById('dbStatus');

// Cancellation Section Elements
const cancelBookingSelectEl = document.getElementById('cancelBookingSelect');
const cancelBookingIdInputEl = document.getElementById('cancelBookingIdInput');
const cancelReasonSelectEl = document.getElementById('cancelReasonSelect');
const cancelledHistoryListEl = document.getElementById('cancelledHistoryList');

// Login Elements
const loginModalEl = document.getElementById('loginModal');
const loginFormEl = document.getElementById('loginForm');
const loginRollNoEl = document.getElementById('loginRollNo');
const loginPassEl = document.getElementById('loginPass');
const loginNameEl = document.getElementById('loginName');
const loginProgrammeEl = document.getElementById('loginProgramme');
const loginErrorEl = document.getElementById('loginError');

// Default date to today
dateEl.value = new Date().toISOString().split('T')[0];

function getApiErrorMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data.detail === 'string') return data.detail;
  if (Array.isArray(data.detail) && data.detail.length) {
    return data.detail.map(item => item.msg || JSON.stringify(item)).join('; ');
  }
  return data.error || fallback;
}

/* ================= BOOT ANIMATION SEQUENCE ================= */
function runBootSequence() {
  const bootScreen = document.getElementById('bootScreen');
  const progressBar = document.getElementById('bootProgressBar');
  const bootLog = document.getElementById('bootLog');
  const skipBtn = document.getElementById('skipBootBtn');

  const steps = [
    { pct: 25, text: 'Mounting KRMU Central Library Level 2 Grid...' },
    { pct: 55, text: 'Handshaking with TiDB / MySQL (krmu_library_db)...' },
    { pct: 85, text: 'Verifying Slot Lock & Audit Log Integrity...' },
    { pct: 100, text: 'System Online. Please Authenticate Student ID.' }
  ];

  let idx = 0;
  const finishBoot = () => {
    bootScreen.classList.add('fade-out');
    if (!sessionStorage.getItem('krmuLoggedInRoll')) {
      loginModalEl.classList.remove('hidden');
    }
  };

  skipBtn.addEventListener('click', finishBoot);

  const timer = setInterval(() => {
    if (idx < steps.length) {
      progressBar.style.width = steps[idx].pct + '%';
      bootLog.textContent = steps[idx].text;
      idx++;
    } else {
      clearInterval(timer);
      setTimeout(finishBoot, 350);
    }
  }, 420);
}

/* ================= LOGIN GATE (ID = ROLL NO, PASS = LAST 3 DIGITS) ================= */
function getExpectedPass(roll) {
  const clean = roll.trim();
  return clean.length >= 3 ? clean.slice(-3) : '';
}

document.getElementById('autofillPassBtn').addEventListener('click', () => {
  const expected = getExpectedPass(loginRollNoEl.value);
  if (expected) {
    loginPassEl.value = expected;
    loginErrorEl.classList.add('hidden');
  }
});

loginFormEl.addEventListener('submit', (e) => {
  e.preventDefault();
  const roll = loginRollNoEl.value.trim();
  const pass = loginPassEl.value.trim();
  const name = loginNameEl.value.trim() || 'Prachi Sharma';
  const prog = loginProgrammeEl.value.trim() || 'B.Tech CSE (AI & ML)';
  const expectedPass = getExpectedPass(roll);

  if (roll.length < 3) {
    loginErrorEl.textContent = 'Enter a valid Roll Number (at least 3 characters).';
    loginErrorEl.classList.remove('hidden');
    return;
  }

  if (pass !== expectedPass) {
    loginErrorEl.textContent = `Invalid password. Use the last 3 digits of Roll No (${expectedPass}).`;
    loginErrorEl.classList.remove('hidden');
    return;
  }

  loginErrorEl.classList.add('hidden');
  sessionStorage.setItem('krmuLoggedInRoll', roll);
  rollNoEl.value = roll;
  fullNameEl.value = name;
  programmeEl.value = prog;
  document.getElementById('statStudent').textContent = roll;

  loginModalEl.classList.add('hidden');
  showToast(`Welcome, ${name} (${roll})!`);
  loadSeats();
  loadMyBookings();
});

document.getElementById('logoutBtn').addEventListener('click', () => {
  sessionStorage.removeItem('krmuLoggedInRoll');
  loginRollNoEl.value = rollNoEl.value;
  loginPassEl.value = '';
  loginErrorEl.classList.add('hidden');
  loginModalEl.classList.remove('hidden');
});

/* ================= NAVIGATION (ALL 4 TABS) & THEME ================= */
const navLinks = document.querySelectorAll('.nav-link[data-target]');

function setActiveNav(targetId) {
  navLinks.forEach(link => {
    link.classList.toggle('active', link.dataset.target === targetId);
  });
}

navLinks.forEach(link => {
  link.addEventListener('click', (e) => {
    const targetId = link.dataset.target;
    const targetEl = document.getElementById(targetId);
    if (!targetEl) return;

    e.preventDefault();
    setActiveNav(targetId);

    targetEl.scrollIntoView({ behavior: 'smooth', block: 'start' });
    targetEl.classList.remove('nav-focus-flash');
    void targetEl.offsetWidth;
    targetEl.classList.add('nav-focus-flash');
    setTimeout(() => targetEl.classList.remove('nav-focus-flash'), 900);

    if (targetId === 'reservationsSection' || targetId === 'cancellationSection') {
      loadMyBookings();
    }
  });
});

window.addEventListener('scroll', () => {
  const scrollPos = window.scrollY + 120;
  for (const link of navLinks) {
    const section = document.getElementById(link.dataset.target);
    if (!section) continue;
    const top = section.offsetTop;
    const height = section.offsetHeight;
    if (scrollPos >= top && scrollPos < top + height) {
      setActiveNav(link.dataset.target);
      break;
    }
  }
}, { passive: true });

const themeBtn = document.getElementById('themeToggleBtn');
themeBtn.addEventListener('click', () => {
  const root = document.documentElement;
  const isDark = root.getAttribute('data-theme') === 'dark';
  root.setAttribute('data-theme', isDark ? 'light' : 'dark');
  themeBtn.textContent = isDark ? '🌙' : '☀️';
});

function showToast(msg, isError = false) {
  const toast = document.getElementById('toast');
  toast.textContent = msg;
  toast.style.background = isError ? '#b91c1c' : '#15803d';
  toast.classList.remove('hidden');
  setTimeout(() => toast.classList.add('hidden'), 3500);
}

/* ================= SEAT RENDERING & SEARCH/FILTER ================= */
function renderSeatGrid() {
  const zoneFilter = zoneEl.value;
  const query = searchEl.value.trim().toLowerCase();
  const availOnly = availableOnlyEl.checked;

  const filtered = cachedSeats.filter(seat => {
    const isOccupied = Boolean(seat.booking_id);
    if (zoneFilter !== 'ALL' && seat.zone_id !== zoneFilter) return false;
    if (availOnly && isOccupied) return false;
    if (query) {
      const haystack = `${seat.seat_id} ${seat.seat_label} ${seat.zone_name} ${seat.amenities}`.toLowerCase();
      if (!haystack.includes(query)) return false;
    }
    return true;
  });

  if (!filtered.length) {
    seatGridEl.innerHTML = '<p class="muted">No seats match the current search or filter criteria.</p>';
    return;
  }

  seatGridEl.innerHTML = filtered.map(seat => {
    const isOccupied = Boolean(seat.booking_id);
    return `
      <div class="seat-card ${isOccupied ? 'occupied' : 'available'}"
           onclick="${isOccupied ? '' : `openBookingModal('${seat.seat_id}', '${seat.seat_label}', ${seat.capacity})`}">
        <div class="seat-top">
          <span class="seat-id">${seat.seat_id}</span>
          <span class="badge ${isOccupied ? 'occupied' : 'avail'}">
            ${isOccupied ? `Booked (${seat.booked_by})` : `Available • Cap ${seat.capacity}`}
          </span>
        </div>
        <div class="seat-zone">${seat.zone_name}</div>
        <div class="seat-amenities">${seat.amenities}</div>
      </div>
    `;
  }).join('');
}

/* ================= API CALLS ================= */
async function loadSeats() {
  try {
    const res = await fetch(`${API_BASE}/seats?date=${dateEl.value}&slot_id=${slotEl.value}`);
    const data = await res.json();
    if (!res.ok) throw new Error(getApiErrorMessage(data, 'Failed to load seats'));

    cachedSeats = Array.isArray(data) ? data : [];
    dbStatusEl.textContent = '● SQL Online';

    const occupiedCount = cachedSeats.filter(s => Boolean(s.booking_id)).length;
    const availCount = cachedSeats.length - occupiedCount;

    document.getElementById('statTotal').textContent = cachedSeats.length;
    document.getElementById('statAvailable').textContent = availCount;
    document.getElementById('statOccupied').textContent = occupiedCount;
    document.getElementById('navOccupancy').textContent = `Free: ${availCount}/${cachedSeats.length}`;

    renderSeatGrid();
  } catch (err) {
    dbStatusEl.textContent = '● Offline';
  }
}

async function loadMyBookings() {
  const roll = rollNoEl.value.trim();
  document.getElementById('statStudent').textContent = roll || 'Guest';
  if (!roll) return;

  try {
    const res = await fetch(`${API_BASE}/bookings/${encodeURIComponent(roll)}`);
    const data = await res.json();
    if (!res.ok) throw new Error(getApiErrorMessage(data, 'Failed to load bookings'));

    const bookings = Array.isArray(data) ? data : [];
    const activeBookings = bookings.filter(b => ['CONFIRMED', 'CHECKED_IN'].includes(b.status));
    const cancelledBookings = bookings.filter(b => b.status === 'CANCELLED');

    document.getElementById('navBookingCount').textContent = activeBookings.length;

    cancelBookingSelectEl.innerHTML =
      `<option value="">-- Choose active booking (${activeBookings.length}) --</option>` +
      activeBookings.map(b => {
        const d = String(b.booking_date).split('T')[0];
        return `<option value="${b.booking_id}">${b.booking_id} • ${b.seat_id} (${d} • ${b.slot_label})</option>`;
      }).join('');

    if (!cancelledBookings.length) {
      cancelledHistoryListEl.innerHTML = '<p class="muted">No cancelled bookings yet.</p>';
    } else {
      cancelledHistoryListEl.innerHTML = cancelledBookings.slice(0, 4).map(b => {
        const d = String(b.booking_date).split('T')[0];
        return `<div class="cancelled-pill-row"><strong>${b.booking_id}</strong> • ${b.seat_id} (${d} • ${b.slot_label})</div>`;
      }).join('');
    }

    if (!activeBookings.length) {
      bookingsListEl.innerHTML = '<p class="muted">No active bookings found in SQL for this Roll No.</p>';
      return;
    }

    bookingsListEl.innerHTML = activeBookings.map(b => {
      const dateStr = String(b.booking_date).split('T')[0];
      const safeLabel = encodeURIComponent(b.seat_label);
      const safeSlot = encodeURIComponent(b.slot_label);
      return `
        <div class="booking-item">
          <h4>${b.seat_id} — ${b.seat_label} (${b.status})</h4>
          <div class="booking-meta">
            <strong>ID:</strong> ${b.booking_id} | <strong>PIN:</strong> ${b.checkin_pin}<br/>
            <strong>Date:</strong> ${dateStr} • ${b.slot_label}
          </div>
          <div class="booking-actions">
            <button class="btn-outline" onclick="openPassModal('${b.booking_id}', '${b.seat_id}', '${safeLabel}', '${b.checkin_pin}', '${b.status}', '${b.roll_no}', '${dateStr}', '${safeSlot}')">Pass</button>
            ${b.status === 'CONFIRMED' ? `
              <button class="btn-primary" onclick="checkInBooking('${b.booking_id}', '${b.checkin_pin}')">Check In (PIN)</button>
            ` : ''}
            <button class="btn-danger" onclick="prepareCancellation('${b.booking_id}')">Cancel</button>
          </div>
        </div>
      `;
    }).join('');
  } catch (err) {
    bookingsListEl.innerHTML = `<p class="muted">${err.message || 'Start FastAPI backend to load reservations.'}</p>`;
  }
}

/* ================= CANCELLATION SECTION HANDLERS ================= */
window.prepareCancellation = (bookingId) => {
  cancelBookingSelectEl.value = bookingId;
  cancelBookingIdInputEl.value = bookingId;
  const cancelSection = document.getElementById('cancellationSection');
  setActiveNav('cancellationSection');
  cancelSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
  cancelSection.classList.remove('nav-focus-flash');
  void cancelSection.offsetWidth;
  cancelSection.classList.add('nav-focus-flash');
  setTimeout(() => cancelSection.classList.remove('nav-focus-flash'), 900);
};

cancelBookingSelectEl.addEventListener('change', () => {
  if (cancelBookingSelectEl.value) {
    cancelBookingIdInputEl.value = cancelBookingSelectEl.value;
  }
});

document.getElementById('cancelForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const bookingId = cancelBookingIdInputEl.value.trim().toUpperCase();
  const reason = cancelReasonSelectEl.value;
  if (!bookingId) return showToast('Enter or select a Booking ID to cancel.', true);

  await cancelBooking(bookingId, reason);
  cancelBookingIdInputEl.value = '';
  cancelBookingSelectEl.value = '';
});

window.cancelBooking = async (booking_id, reason = 'Cancelled by student') => {
  const res = await fetch(`${API_BASE}/bookings/${encodeURIComponent(booking_id)}/cancel`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ reason })
  });
  const data = await res.json();
  if (!res.ok) return showToast(getApiErrorMessage(data, 'Cancellation failed.'), true);

  showToast(data.message || 'Booking cancelled in SQL database.');
  loadSeats();
  loadMyBookings();
};

/* ================= BOOKING PASS MODAL ================= */
window.openPassModal = (bookingId, seatId, encodedLabel, pin, status, rollNo, dateStr, encodedSlot) => {
  document.getElementById('passSeatTitle').textContent = `${seatId} — ${decodeURIComponent(encodedLabel)}`;
  document.getElementById('passPinValue').textContent = pin;
  document.getElementById('passBookingId').textContent = bookingId;
  document.getElementById('passStatus').textContent = status;
  document.getElementById('passRollNo').textContent = rollNo;
  document.getElementById('passDate').textContent = dateStr;
  document.getElementById('passSlot').textContent = decodeURIComponent(encodedSlot);
  document.getElementById('passModal').classList.remove('hidden');
};

document.getElementById('closePassModalBtn').onclick = () => {
  document.getElementById('passModal').classList.add('hidden');
};
document.getElementById('printPassBtn').onclick = () => window.print();

/* ================= DBMS INSIGHTS MODAL ================= */
document.getElementById('insightsBtn').addEventListener('click', async () => {
  document.getElementById('insightsModal').classList.remove('hidden');
  const utilBody = document.getElementById('utilizationTableBody');
  const auditBody = document.getElementById('auditTableBody');
  utilBody.innerHTML = '<tr><td colspan="5" class="muted">Loading view...</td></tr>';
  auditBody.innerHTML = '<tr><td colspan="5" class="muted">Loading audit log...</td></tr>';

  try {
    const res = await fetch(`${API_BASE}/insights`);
    const data = await res.json();
    if (!res.ok) throw new Error(getApiErrorMessage(data, 'Failed to load insights'));

    utilBody.innerHTML = (data.utilization || []).map(row => `
      <tr>
        <td><strong>${row.zone_id}</strong> — ${row.zone_name}</td>
        <td>${row.total_seats}</td>
        <td>${row.total_bookings}</td>
        <td>${row.checked_in_count}</td>
        <td>${row.cancelled_count}</td>
      </tr>
    `).join('') || '<tr><td colspan="5" class="muted">No utilization rows.</td></tr>';

    auditBody.innerHTML = (data.auditLogs || []).map(log => `
      <tr>
        <td>#${log.log_id}</td>
        <td>${log.booking_id}</td>
        <td>${log.old_status || 'NEW'} → <strong>${log.new_status}</strong></td>
        <td>${log.remarks || ''}</td>
        <td>${new Date(log.changed_at).toLocaleString()}</td>
      </tr>
    `).join('') || '<tr><td colspan="5" class="muted">No audit entries yet.</td></tr>';
  } catch (err) {
    utilBody.innerHTML = `<tr><td colspan="5" class="text-red">${err.message}</td></tr>`;
    auditBody.innerHTML = '';
  }
});

document.getElementById('closeInsightsModalBtn').onclick = () => {
  document.getElementById('insightsModal').classList.add('hidden');
};

/* ================= BOOKING ACTIONS ================= */
window.openBookingModal = (seatId, label, capacity) => {
  selectedSeat = { seatId, label, capacity };
  document.getElementById('modalTitle').textContent = `Reserve ${seatId} (${label})`;
  document.getElementById('modalDetails').textContent = `Date: ${dateEl.value} | Max Capacity: ${capacity}`;
  const groupInput = document.getElementById('groupSize');
  groupInput.max = capacity;
  groupInput.value = 1;
  document.getElementById('groupSizeWrapper').style.display = capacity > 1 ? 'flex' : 'none';
  document.getElementById('bookingModal').classList.remove('hidden');
};

document.getElementById('closeModalBtn').onclick = () => {
  document.getElementById('bookingModal').classList.add('hidden');
};

document.getElementById('confirmBookBtn').onclick = async () => {
  const payload = {
    roll_no: rollNoEl.value.trim(),
    full_name: fullNameEl.value.trim(),
    programme: programmeEl.value.trim(),
    seat_id: selectedSeat.seatId,
    slot_id: Number(slotEl.value),
    booking_date: dateEl.value,
    group_size: Number(document.getElementById('groupSize').value)
  };

  const res = await fetch(`${API_BASE}/bookings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });
  const data = await res.json();

  document.getElementById('bookingModal').classList.add('hidden');
  if (!res.ok) return showToast(getApiErrorMessage(data, 'Booking failed'), true);

  showToast(`Booked ${selectedSeat.seatId}! ID: ${data.booking_id} | PIN: ${data.checkin_pin}`);
  cancelBookingIdInputEl.value = data.booking_id;
  loadSeats();
  loadMyBookings();
};

window.checkInBooking = async (booking_id, pin) => {
  const res = await fetch(`${API_BASE}/bookings/checkin`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ booking_id, pin })
  });
  const data = await res.json();
  if (!res.ok) return showToast(getApiErrorMessage(data, 'Check-in failed'), true);
  showToast(data.message);
  loadSeats();
  loadMyBookings();
};

// Event listeners
[dateEl, slotEl].forEach(el => el.addEventListener('change', loadSeats));
[zoneEl, availableOnlyEl].forEach(el => el.addEventListener('change', renderSeatGrid));
searchEl.addEventListener('input', renderSeatGrid);
document.getElementById('clearFiltersBtn').addEventListener('click', () => {
  zoneEl.value = 'ALL';
  searchEl.value = '';
  availableOnlyEl.checked = false;
  renderSeatGrid();
});
rollNoEl.addEventListener('change', loadMyBookings);
document.getElementById('refreshBtn').addEventListener('click', () => { loadSeats(); loadMyBookings(); });

// Start Boot Sequence & Initial Data Load
runBootSequence();
loadSeats();
loadMyBookings();