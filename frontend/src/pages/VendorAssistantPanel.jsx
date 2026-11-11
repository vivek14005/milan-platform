import { useState } from "react";
import { useNavigate } from "react-router-dom";


const getToken = () =>
  localStorage.getItem("milan_token") || sessionStorage.getItem("milan_token");

const QUICK_COMMANDS = [
  "Open dashboard",
  "Open enquiries",
  "Open packages",
  "December calendar dikhao",
  "15 December 2026 available karo",
  "20 December 2026 discussion mark karo",
  "25 December 2026 booked karo",
];

export default function VendorAssistantPanel({ onCalendarUpdated, onShowMonth }) {
  const navigate = useNavigate();
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [pendingAction, setPendingAction] = useState(null);
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Namaste! Main predefined commands se calendar aur vendor pages manage karne mein help kar sakta hoon.",
    },
  ]);

  const addMessage = (role, text) =>
    setMessages((current) => [...current, { role, text }]);

  const checkDate = async (action, token) => {
    const selected = new Date(`${action.calendar_date}T00:00:00`);
    const response = await fetch(
      `/api/vendor-calendar/month?year=${selected.getFullYear()}&month=${selected.getMonth() + 1}`,
      { headers: { Accept: "application/json", Authorization: `Bearer ${token}` } }
    );
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Unable to check this date.");
    const day = (data.days || []).find((item) => item.date === action.calendar_date);
    addMessage("assistant", day
      ? `${action.calendar_date} ka status ${day.status} (${day.color}) hai.`
      : "Is date ka calendar status nahi mila.");
  };

  const runCommand = async (command = input) => {
    const message = command.trim();
    const token = getToken();
    if (!message || loading) return;
    if (!token) {
      addMessage("assistant", "Session expire ho gayi hai. Please dobara login karein.");
      return;
    }

    addMessage("vendor", message);
    setInput("");
    setLoading(true);

    try {
      const response = await fetch("/api/vendor-assistant/chat", {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ message }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Assistant command failed.");

      addMessage("assistant", data.message);
      const action = data.action;
      if (!action) return;

      if (action.action_type === "navigate" && action.path) navigate(action.path);
      if (action.action_type === "show_month") {
        onShowMonth?.(action.year, action.month);
        document.querySelector(".milan-calendar-shell")?.scrollIntoView({ behavior: "smooth" });
      }
      if (action.action_type === "check_date") await checkDate(action, token);
      if (action.action_type === "update_calendar" && data.requires_confirmation) {
        setPendingAction(action);
      }
    } catch (error) {
      addMessage("assistant", error.message || "Assistant is unavailable right now.");
    } finally {
      setLoading(false);
    }
  };

  const confirmAction = async () => {
    const token = getToken();
    if (!token || !pendingAction) return;
    try {
      setLoading(true);
      const response = await fetch("/api/vendor-assistant/execute", {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ action: pendingAction, confirmation_accepted: true }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || "Unable to complete action.");
      addMessage("assistant", `${data.message} Please calendar ek baar check kar lein.`);
      setPendingAction(null);
      await onCalendarUpdated?.();
    } catch (error) {
      addMessage("assistant", error.message || "Unable to complete action.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="milan-assistant">
      <div className="milan-assistant-heading">
        <div><span>FREE VENDOR TOOL</span><h2>Milan Vendor Assistant</h2></div>
        <b>● Online</b>
      </div>

      <div className="milan-assistant-capabilities">
        <strong>Assistant kya kar sakta hai?</strong>
        <p>Calendar status check/change, month calendar, Dashboard, Enquiries, Packages, Bookings, Profile aur Verification pages open kar sakta hai.</p>
        <small>Sirf listed predefined commands supported hain. Calendar update confirmation ke baad hi hoga.</small>
      </div>

      <div className="milan-assistant-messages" aria-live="polite">
        {messages.map((message, index) => (
          <div className={`milan-assistant-message ${message.role}`} key={`${message.role}-${index}`}>
            {message.text}
          </div>
        ))}
        {loading && <div className="milan-assistant-message assistant">Working...</div>}
      </div>

      <div className="milan-assistant-quick">
        {QUICK_COMMANDS.map((command) => (
          <button type="button" key={command} onClick={() => runCommand(command)}>{command}</button>
        ))}
      </div>

      <form className="milan-assistant-form" onSubmit={(event) => { event.preventDefault(); runCommand(); }}>
        <input value={input} onChange={(event) => setInput(event.target.value)} maxLength={300}
          placeholder="Example: 22 December 2026 booked karo" />
        <button type="submit" disabled={loading || !input.trim()}>Send →</button>
      </form>

      {pendingAction && (
        <div className="milan-assistant-confirm-overlay">
          <div className="milan-assistant-confirm" role="alertdialog" aria-modal="true">
            <span>!</span>
            <h2>Calendar status change karein?</h2>
            <p><strong>{pendingAction.calendar_date}</strong> ko <strong>{pendingAction.calendar_status}</strong> mark kiya जाएगा.</p>
            <div className="milan-assistant-warning">Yeh change aapki instruction par ho raha hai. Assistant galti kar sakta hai—date aur booking details जरूर check karein. Calendar Green karne se confirmed booking cancel नहीं होगी.</div>
            <div className="milan-assistant-confirm-actions">
              <button type="button" onClick={() => setPendingAction(null)}>Cancel</button>
              <button type="button" className="confirm" onClick={confirmAction} disabled={loading}>Yes, Confirm Change</button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
