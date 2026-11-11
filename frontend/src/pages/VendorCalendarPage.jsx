import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./VendorCalendarPage.css";
const getToken = () =>
  localStorage.getItem("milan_token") ||
  sessionStorage.getItem("milan_token");

const STATUS_META = {
  available: { label: "Available", color: "Green" },
  discussion: { label: "Discussion", color: "Yellow" },
  booked: { label: "Booked", color: "Red" },
};

const monthTitle = (year, month) =>
  new Intl.DateTimeFormat("en-IN", {
    month: "long",
    year: "numeric",
  }).format(new Date(year, month - 1, 1));

export default function VendorCalendarPage() {
  const navigate = useNavigate();
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);
  const [days, setDays] = useState([]);
  const [selectedDay, setSelectedDay] = useState(null);
  const [nextStatus, setNextStatus] = useState("available");
  const [reason, setReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);

  const loadCalendar = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setError("Please log in again to view your calendar.");
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      const response = await fetch(
        `/api/vendor-calendar/month?year=${year}&month=${month}`,
        {
          headers: {
            Accept: "application/json",
            Authorization: `Bearer ${token}`,
          },
        }
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || "Unable to load calendar.");
      }
      setDays(Array.isArray(data.days) ? data.days : []);
      setSelectedDay(null);
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Unable to load calendar.");
    } finally {
      setLoading(false);
    }
  }, [year, month]);

  useEffect(() => {
    loadCalendar();
  }, [loadCalendar]);

  const leadingBlanks = useMemo(
    () => new Date(year, month - 1, 1).getDay(),
    [year, month]
  );

  const changeMonth = (offset) => {
    const target = new Date(year, month - 1 + offset, 1);
    setYear(target.getFullYear());
    setMonth(target.getMonth() + 1);
  };

  const openDay = (day) => {
    setSelectedDay(day);
    setNextStatus(day.status);
    setReason(day.reason || "");
    setConfirmOpen(false);
  };

  const saveStatus = async () => {
    const token = getToken();
    if (!token || !selectedDay) return;

    try {
      setSaving(true);
      const response = await fetch("/api/vendor-calendar/day", {
        method: "PUT",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          calendar_date: selectedDay.date,
          status: nextStatus,
          reason: reason.trim() || null,
          confirmation_accepted: true,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || "Unable to update calendar.");
      }
      setConfirmOpen(false);
      await loadCalendar();
    } catch (requestError) {
      setError(requestError.message || "Unable to update calendar.");
    } finally {
      setSaving(false);
    }
  };

  const resetManualStatus = async () => {
    const token = getToken();
    if (!token || !selectedDay) return;

    try {
      setSaving(true);
      const response = await fetch(
        `/api/vendor-calendar/day/${selectedDay.date}`,
        {
          method: "DELETE",
          headers: {
            Accept: "application/json",
            Authorization: `Bearer ${token}`,
          },
        }
      );
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || "Unable to reset calendar date.");
      }
      await loadCalendar();
    } catch (requestError) {
      setError(requestError.message || "Unable to reset calendar date.");
    } finally {
      setSaving(false);
    }
  };

  const conflict =
    selectedDay?.has_confirmed_booking && nextStatus !== "booked";

  return (
    <main className="milan-calendar-page">
      <header className="milan-calendar-topbar">
        <button type="button" onClick={() => navigate("/vendor-dashboard")}>
          ← Back to Dashboard
        </button>
        <span>Milan<i>•</i></span>
        <small>VENDOR CALENDAR</small>
      </header>

      <section className="milan-calendar-hero">
        <p>PLAN WITH CONFIDENCE</p>
        <h1>Your Booking Calendar</h1>
        <span>Review availability, discussions and confirmed celebrations in one place.</span>
      </section>
      <section className="milan-calendar-shell">
        <div className="milan-calendar-toolbar">
          <button type="button" onClick={() => changeMonth(-1)} aria-label="Previous month">←</button>
          <h2>{monthTitle(year, month)}</h2>
          <button type="button" onClick={() => changeMonth(1)} aria-label="Next month">→</button>
        </div>

        <div className="milan-calendar-legend">
          <span><i className="available" /> Available</span>
          <span><i className="discussion" /> Discussion</span>
          <span><i className="booked" /> Booked</span>
        </div>

        {error && <div className="milan-calendar-error" role="alert">{error}</div>}

        {loading ? (
          <div className="milan-calendar-loading">Loading calendar...</div>
        ) : (
          <div className="milan-calendar-grid-wrap">
            <div className="milan-calendar-grid weekday-row">
              {["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map((name) => (
                <strong key={name}>{name}</strong>
              ))}
            </div>
            <div className="milan-calendar-grid day-grid">
              {Array.from({ length: leadingBlanks }).map((_, index) => (
                <span className="calendar-blank" key={`blank-${index}`} />
              ))}
              {days.map((day) => (
                <button
                  type="button"
                  key={day.date}
                  className={`calendar-day status-${day.status} ${day.has_status_conflict ? "has-conflict" : ""}`}
                  onClick={() => openDay(day)}
                >
                  <b>{day.day}</b>
                  <span>{STATUS_META[day.status]?.label || day.status}</span>
                  {day.enquiries?.length > 0 && <small>{day.enquiries.length} enquiry</small>}
                  {day.has_manual_override && <em>Manual</em>}
                  {day.has_status_conflict && <mark>!</mark>}
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      {selectedDay && (
        <div className="milan-day-overlay" onMouseDown={(event) => {
          if (event.target === event.currentTarget) setSelectedDay(null);
        }}>
          <section className="milan-day-panel" role="dialog" aria-modal="true">
            <button className="milan-day-close" type="button" onClick={() => setSelectedDay(null)}>×</button>
            <p>CALENDAR DATE</p>
            <h2>{new Intl.DateTimeFormat("en-IN", { dateStyle: "long" }).format(new Date(`${selectedDay.date}T00:00:00`))}</h2>
            <div className={`milan-current-status status-${selectedDay.status}`}>
              Current: {STATUS_META[selectedDay.status]?.label}
            </div>

            {selectedDay.enquiries?.map((enquiry) => (
              <div className="milan-calendar-enquiry" key={enquiry.id}>
                <strong>{enquiry.customer_name}</strong>
                <span>{enquiry.package_name || "Custom Wedding Service"}</span>
                <button type="button" onClick={() => navigate(`/booking-conversation/${enquiry.id}`)}>
                  Open Conversation →
                </button>
              </div>
            ))}

            <label>
              Change status
              <select value={nextStatus} onChange={(event) => setNextStatus(event.target.value)}>
                <option value="available">Green — Available</option>
                <option value="discussion">Yellow — Discussion</option>
                <option value="booked">Red — Booked / Blocked</option>
              </select>
            </label>
            <label>
              Reason (optional)
              <textarea value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} placeholder="Why are you changing this date?" />
            </label>

            {conflict && (
              <div className="milan-conflict-warning">
                <strong>Confirmed booking exists</strong>
                <span>This calendar change will not cancel the customer booking.</span>
              </div>
            )}

            <div className="milan-day-actions">
              {selectedDay.has_manual_override && (
                <button type="button" className="reset" disabled={saving} onClick={resetManualStatus}>
                  Reset to Automatic
                </button>
              )}
              <button type="button" disabled={saving} onClick={() => setConfirmOpen(true)}>
                Review Change
              </button>
            </div>
          </section>
        </div>
      )}

      {confirmOpen && selectedDay && (
        <div className="milan-confirm-calendar-overlay">
          <section className="milan-confirm-calendar" role="alertdialog" aria-modal="true">
            <span className="milan-confirm-icon">!</span>
            <p>CONFIRM CALENDAR CHANGE</p>
            <h2>Change {selectedDay.date} to {STATUS_META[nextStatus].label}?</h2>
            <div className="milan-ai-notice">
              This change is being made on your instruction. AI-assisted actions may contain errors. Please verify the date, booking details and selected status before confirming.
            </div>
            {conflict && <strong className="milan-confirm-conflict">A confirmed booking exists on this date.</strong>}
            <div>
              <button type="button" className="cancel" onClick={() => setConfirmOpen(false)}>Cancel</button>
              <button type="button" disabled={saving} onClick={saveStatus}>{saving ? "Saving..." : "Yes, Change Status"}</button>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
