import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import "./MyBookingsPage.css";

const getToken = () =>
  localStorage.getItem("milan_token") ||
  sessionStorage.getItem("milan_token");

const money = (value) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number(value || 0));

const weddingDate = (value) => {
  if (!value) return "Date not provided";
  const date = new Date(`${value}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "long",
    year: "numeric",
  }).format(date);
};

export default function MyBookingsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadBookings = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setError("Please log in to view your bookings.");
      setLoading(false);
      return;
    }

    try {
      setLoading(true);
      const response = await fetch("/api/bookings/me", {
        headers: {
          Accept: "application/json",
          Authorization: `Bearer ${token}`,
        },
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(result.detail || "Unable to load bookings.");
      }
      setData(result);
      setError("");
    } catch (requestError) {
      setError(requestError.message || "Unable to load bookings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBookings();
  }, [loadBookings]);

  const role = data?.participant_role;
  const isVendor = role === "vendor";
  const bookings = Array.isArray(data?.bookings) ? data.bookings : [];
  const backPath = isVendor ? "/vendor-dashboard" : "/customer-dashboard";

  return (
    <main className="milan-bookings-page">
      <header className="milan-bookings-topbar">
        <button type="button" onClick={() => navigate(backPath)}>← Back</button>
        <span>Milan<i>•</i></span>
        <small>{isVendor ? "VENDOR BOOKINGS" : "MY WEDDING BOOKINGS"}</small>
      </header>

      <section className="milan-bookings-hero">
        <p>YOUR MILAN JOURNEY</p>
        <h1>{isVendor ? "Upcoming Celebrations" : "Your Wedding Bookings"}</h1>
        <span>
          {isVendor
            ? "Track confirmed customers, wedding dates and payment progress."
            : "Everything agreed with your wedding professionals, in one place."}
        </span>
      </section>

      <section className="milan-bookings-content">
        {loading ? (
          <div className="milan-bookings-state">Loading your bookings...</div>
        ) : error ? (
          <div className="milan-bookings-state error">
            <h2>Unable to load bookings</h2>
            <p>{error}</p>
            <button type="button" onClick={loadBookings}>Try Again</button>
          </div>
        ) : bookings.length === 0 ? (
          <div className="milan-bookings-state empty">
            <span>♡</span>
            <h2>No confirmed bookings yet</h2>
            <p>A booking appears here after both sides finalise the price.</p>
          </div>
        ) : (
          <div className="milan-bookings-list">
            {bookings.map((booking) => {
              const partner = isVendor ? booking.customer : booking.vendor;
              const partnerName = isVendor
                ? partner.full_name
                : partner.business_name;

              return (
                <article className="milan-booking-card" key={booking.enquiry_id}>
                  <header>
                    <div>
                      <p>{booking.booking_id}</p>
                      <h2>{partnerName}</h2>
                      <span>
                        {isVendor
                          ? "Milan Customer"
                          : `${booking.vendor.category}${booking.vendor.is_verified ? " • Verified" : ""}`}
                      </span>
                    </div>
                    <strong className={`status-${booking.status}`}>
                      {booking.status_label}
                    </strong>
                  </header>

                  <div className="milan-booking-summary">
                    <div><span>Wedding Date</span><strong>{weddingDate(booking.wedding_date)}</strong></div>
                    <div><span>Service</span><strong>{booking.package.name || "Custom Wedding Service"}</strong></div>
                    <div><span>Final Price</span><strong>{money(booking.price.final_price)}</strong></div>
                    <div><span>Remaining</span><strong>{money(booking.price.remaining_amount)}</strong></div>
                  </div>

                  <div className="milan-booking-progress">
                    {booking.timeline.map((step) => (
                      <div className={step.complete ? "complete" : "pending"} key={step.key}>
                        <span>{step.complete ? "✓" : "○"}</span>
                        <small>{step.label}</small>
                      </div>
                    ))}
                  </div>

                  <div className="milan-booking-payment-line">
                    <span>
                      {isVendor ? "Amount received" : "Vendor received"}
                      <strong>{money(booking.price.amount_received)}</strong>
                    </span>
                    <span>
                      {booking.price.payment_complete ? "Paid in full" : "Payment remaining"}
                      <strong>{money(booking.price.remaining_amount)}</strong>
                    </span>
                  </div>

                  <footer>
                    <button
                      type="button"
                      onClick={() => navigate(`/booking-conversation/${booking.enquiry_id}`)}
                    >
                      Open Conversation
                    </button>
                    <button
                      type="button"
                      className="receipt"
                      onClick={() => navigate(`/booking-receipt/${booking.enquiry_id}`)}
                    >
                      View Receipt
                    </button>
                  </footer>
                </article>
              );
            })}
          </div>
        )}
      </section>
    </main>
  );
}
