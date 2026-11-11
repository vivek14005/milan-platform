import { useCallback, useEffect, useState } from "react";
import "./BookingCancellationPanel.css";

const API_URL = "/api";

const getToken = () =>
  localStorage.getItem("milan_token") || sessionStorage.getItem("milan_token");

async function readResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((item) => item.msg).join(", ")
      : data.detail;
    throw new Error(detail || "Unable to complete cancellation action.");
  }
  return data;
}

export default function BookingCancellationPanel({
  enquiryId,
  bookingStatus,
  participantRole,
  onBookingUpdated,
}) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [dialog, setDialog] = useState(null);
  const [reason, setReason] = useState("");
  const [reviewNote, setReviewNote] = useState("");

  const authenticatedRequest = async (path, options = {}) => {
    const token = getToken();
    if (!token) throw new Error("Please log in again to continue.");
    const response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        Accept: "application/json",
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        Authorization: `Bearer ${token}`,
        ...(options.headers || {}),
      },
    });
    return readResponse(response);
  };

  const loadCancellation = useCallback(async ({ silent = false } = {}) => {
    if (!enquiryId) return;
    try {
      if (!silent) setLoading(true);
      const result = await authenticatedRequest(
        `/booking-cancellations/enquiries/${enquiryId}`
      );
      setData(result);
      setError("");
    } catch (requestError) {
      if (!silent) setError(requestError.message);
    } finally {
      if (!silent) setLoading(false);
    }
  }, [enquiryId]);

  useEffect(() => {
    loadCancellation();
    const timer = window.setInterval(
      () => loadCancellation({ silent: true }),
      12000
    );
    return () => window.clearInterval(timer);
  }, [loadCancellation]);

  const closeDialog = () => {
    setDialog(null);
    setReason("");
    setReviewNote("");
  };

  const refreshEverything = async () => {
    await loadCancellation();
    await onBookingUpdated?.();
  };

  const requestCancellation = async (event) => {
    event.preventDefault();
    try {
      setSaving(true);
      setError("");
      await authenticatedRequest(`/booking-cancellations/enquiries/${enquiryId}`, {
        method: "POST",
        body: JSON.stringify({ reason: reason.trim() }),
      });
      closeDialog();
      await refreshEverything();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  const reviewCancellation = async (action) => {
    const pending = data?.pending_cancellation;
    if (!pending) return;
    try {
      setSaving(true);
      setError("");
      await authenticatedRequest(`/booking-cancellations/${pending.id}/review`, {
        method: "PUT",
        body: JSON.stringify({
          action,
          review_note: reviewNote.trim() || null,
        }),
      });
      closeDialog();
      await refreshEverything();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  const withdrawCancellation = async () => {
    const pending = data?.pending_cancellation;
    if (!pending) return;
    try {
      setSaving(true);
      setError("");
      await authenticatedRequest(`/booking-cancellations/${pending.id}/withdraw`, {
        method: "PUT",
        body: JSON.stringify({ confirmation_accepted: true }),
      });
      closeDialog();
      await refreshEverything();
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  const pending = data?.pending_cancellation;
  const effectiveStatus = data?.booking_status || bookingStatus;
  const isCancelled = effectiveStatus?.toLowerCase() === "cancelled";
  const isCompleted = effectiveStatus?.toLowerCase() === "completed";
  const canRequest = !loading && !pending && !isCancelled && !isCompleted &&
    effectiveStatus?.toLowerCase() === "accepted";
  const isRequester = pending && pending.requested_by_role === participantRole;
  const canReview = pending && !isRequester;

  return (
    <section className={`milan-cancellation-panel ${isCancelled ? "is-cancelled" : ""}`}>
      <div className="milan-cancellation-heading">
        <div>
          <p>BOOKING PROTECTION</p>
          <h2>{isCancelled ? "Booking Cancelled" : "Cancellation & Changes"}</h2>
        </div>
        <span className={`milan-cancellation-status status-${effectiveStatus || "unknown"}`}>
          {isCancelled ? "Cancelled" : pending ? "Request Pending" : "Booking Active"}
        </span>
      </div>

      {error && <div className="milan-cancellation-error" role="alert">{error}</div>}

      {loading ? (
        <p className="milan-cancellation-loading">Loading cancellation status...</p>
      ) : isCancelled ? (
        <div className="milan-cancellation-cancelled">
          <strong>This booking has been cancelled.</strong>
          <p>Chat, payment records and receipts remain saved. Milan does not process refunds; customer and vendor must settle any refund directly.</p>
        </div>
      ) : pending ? (
        <div className="milan-cancellation-pending">
          <div>
            <span>Cancellation requested by {pending.requested_by_role}</span>
            <strong>“{pending.reason}”</strong>
            <small>{pending.requested_at ? new Date(pending.requested_at).toLocaleString("en-IN") : ""}</small>
          </div>

          {isRequester && (
            <button type="button" className="secondary" onClick={() => setDialog("withdraw")}>Withdraw Request</button>
          )}

          {canReview && (
            <div className="milan-cancellation-review-actions">
              <button type="button" className="secondary" onClick={() => setDialog("reject")}>Reject Request</button>
              <button type="button" className="danger" onClick={() => setDialog("accept")}>Accept Cancellation</button>
            </div>
          )}
        </div>
      ) : canRequest ? (
        <div className="milan-cancellation-request-row">
          <div>
            <strong>Need to cancel this booking?</strong>
            <p>A request will be sent to the other participant for approval.</p>
          </div>
          <button type="button" className="danger-outline" onClick={() => setDialog("request")}>Request Cancellation</button>
        </div>
      ) : (
        <p className="milan-cancellation-loading">Cancellation becomes available after the enquiry is accepted.</p>
      )}

      {(data?.cancellations?.length || 0) > 0 && (
        <details className="milan-cancellation-history">
          <summary>View cancellation history ({data.cancellations.length})</summary>
          {data.cancellations.map((item) => (
            <div key={item.id}>
              <strong>{item.status}</strong>
              <span>{item.reason}</span>
              {item.review_note && <small>Review: {item.review_note}</small>}
            </div>
          ))}
        </details>
      )}

      {dialog && (
        <div className="milan-cancellation-overlay" onMouseDown={(event) => {
          if (event.target === event.currentTarget) closeDialog();
        }}>
          <section className="milan-cancellation-modal" role="alertdialog" aria-modal="true">
            <button type="button" className="close" onClick={closeDialog} disabled={saving}>×</button>

            {dialog === "request" && (
              <form onSubmit={requestCancellation}>
                <span className="icon">!</span>
                <h2>Request booking cancellation?</h2>
                <p>The other participant must accept this request before the booking is cancelled.</p>
                <label>Cancellation reason
                  <textarea rows="5" minLength={5} maxLength={1000} required value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    placeholder="Please explain why you need to cancel this booking..." />
                </label>
                <div className="notice">Payment history will remain saved. Any refund must be discussed directly between customer and vendor.</div>
                <div className="actions"><button type="button" className="secondary" onClick={closeDialog}>Go Back</button><button type="submit" className="danger" disabled={saving || reason.trim().length < 5}>{saving ? "Sending..." : "Send Cancellation Request"}</button></div>
              </form>
            )}

            {(dialog === "accept" || dialog === "reject") && (
              <div>
                <span className="icon">!</span>
                <h2>{dialog === "accept" ? "Accept cancellation?" : "Reject cancellation?"}</h2>
                <p>{dialog === "accept" ? "The booking will be cancelled and automatic calendar availability will update." : "The booking will remain active."}</p>
                <label>Review note (optional)
                  <textarea rows="4" maxLength={1000} value={reviewNote} onChange={(event) => setReviewNote(event.target.value)} placeholder="Add a note for the other participant..." />
                </label>
                {dialog === "accept" && <div className="notice">This does not automatically refund any payment. Please verify all payment details before confirming.</div>}
                <div className="actions"><button type="button" className="secondary" onClick={closeDialog}>Go Back</button><button type="button" className={dialog === "accept" ? "danger" : "primary"} disabled={saving} onClick={() => reviewCancellation(dialog)}>{saving ? "Saving..." : dialog === "accept" ? "Yes, Cancel Booking" : "Reject Request"}</button></div>
              </div>
            )}

            {dialog === "withdraw" && (
              <div>
                <span className="icon">?</span>
                <h2>Withdraw cancellation request?</h2>
                <p>The booking will remain active and the other participant will be notified.</p>
                <div className="actions"><button type="button" className="secondary" onClick={closeDialog}>Keep Request</button><button type="button" className="primary" disabled={saving} onClick={withdrawCancellation}>{saving ? "Withdrawing..." : "Yes, Withdraw"}</button></div>
              </div>
            )}
          </section>
        </div>
      )}
    </section>
  );
}
