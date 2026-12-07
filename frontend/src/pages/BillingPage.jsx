import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export default function BillingPage() {
  const { refreshProfile } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const loadBilling = async () => {
    setLoading(true);
    try {
      const res = await apiRequest("/api/billing/subscription");
      setData(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBilling();
  }, []);

  const handleCancel = async () => {
    setError("");
    setNotice("");
    try {
      await apiRequest("/api/billing/cancel", { method: "POST" });
      await loadBilling();
      await refreshProfile();
      setNotice("Subscription cancellation scheduled for the end of your current period.");
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) {
    return (
      <main className="page-center">
        <div className="spinner" />
      </main>
    );
  }

  const sub = data?.subscription || {};
  const ent = data?.entitlements || {};
  const usage = data?.usage || {};
  const history = data?.billing_history || [];

  return (
    <main className="container page-pad narrow">
      <div className="page-head">
        <div>
          <div className="eyebrow">Billing & Usage</div>
          <h1>Subscription Overview</h1>
        </div>
        <Link to="/pricing" className="btn primary">
          Compare plans
        </Link>
      </div>

      {error && <div className="alert error" style={{ marginBottom: "16px" }}>{error}</div>}
      {notice && <div className="alert success" style={{ marginBottom: "16px" }}>{notice}</div>}

      <section className="card">
        <div className="card-head">
          <h3>Active Plan: {sub.plan_name || "Free"}</h3>
          <span className="plan-pill">{(sub.status || "active").toUpperCase()}</span>
        </div>

        <div className="meta-grid">
          <div>
            <small className="muted">Participants / room</small>
            <strong>{ent.max_participants_per_room}</strong>
          </div>
          <div>
            <small className="muted">Max session length</small>
            <strong>{ent.max_session_minutes} min</strong>
          </div>
          <div>
            <small className="muted">Transcript export</small>
            <strong>{ent.allow_transcript_export ? "Enabled" : "Pro / Team only"}</strong>
          </div>
          <div>
            <small className="muted">Period ends</small>
            <strong>
              {sub.current_period_end
                ? new Date(sub.current_period_end).toLocaleDateString()
                : "No expiry (Free)"}
            </strong>
          </div>
        </div>

        {sub.plan_code !== "free" && !sub.cancel_at_period_end && (
          <div className="actions end" style={{ marginTop: "18px" }}>
            <button type="button" className="btn danger" onClick={handleCancel}>
              Cancel at period end
            </button>
          </div>
        )}
        {sub.cancel_at_period_end && (
          <p className="muted small-text" style={{ marginTop: "12px" }}>
            Cancellation scheduled. Your plan will revert to Free after the current billing cycle.
          </p>
        )}
      </section>

      <section className="card" style={{ marginTop: "20px" }}>
        <h3>Usage This Month ({usage.period})</h3>
        <div className="meta-grid" style={{ marginTop: "12px" }}>
          <div>
            <small className="muted">Rooms created</small>
            <strong>
              {usage.rooms_created} / {ent.max_rooms_per_month}
            </strong>
          </div>
          <div>
            <small className="muted">Translated characters</small>
            <strong>
              {(usage.translated_characters || 0).toLocaleString()} /{" "}
              {(ent.max_translated_chars_per_month || 0).toLocaleString()}
            </strong>
          </div>
        </div>
      </section>

      <section className="card" style={{ marginTop: "20px" }}>
        <h3>Billing History</h3>
        {history.length === 0 ? (
          <p className="muted" style={{ marginTop: "10px" }}>No billing events recorded yet.</p>
        ) : (
          <div className="table-wrap" style={{ marginTop: "12px" }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Event</th>
                  <th>Plan</th>
                  <th>Amount</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {history.map((ev) => (
                  <tr key={ev.id}>
                    <td>{new Date(ev.created_at).toLocaleDateString()}</td>
                    <td><code>{ev.event_type}</code></td>
                    <td>{ev.plan_code.toUpperCase()}</td>
                    <td>₹{(ev.amount_paise / 100).toFixed(2)}</td>
                    <td>{ev.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
