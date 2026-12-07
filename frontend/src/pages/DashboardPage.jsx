import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ArrowRight,
  Copy,
  CreditCard,
  PlusCircle,
  Radio,
  Settings,
  Users,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export default function DashboardPage() {
  const { user, profile, resendVerification, reloadUser } = useAuth();
  const navigate = useNavigate();

  const [rooms, setRooms] = useState([]);
  const [billing, setBilling] = useState(null);
  const [joinCode, setJoinCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [copiedCode, setCopiedCode] = useState("");
  const [verifyMsg, setVerifyMsg] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      try {
        const [roomsRes, billingRes] = await Promise.all([
          apiRequest("/api/rooms"),
          apiRequest("/api/billing/subscription"),
        ]);
        if (!active) return;
        setRooms(roomsRes.rooms || []);
        setBilling(billingRes);
      } catch {
        // Handled cleanly in empty state
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  const handleQuickJoin = (e) => {
    e.preventDefault();
    const clean = joinCode.trim().toUpperCase();
    if (!clean) return;
    navigate(`/join/${encodeURIComponent(clean)}`);
  };

  const copyInvite = async (code) => {
    const link = `${window.location.origin}/join/${code}`;
    await navigator.clipboard.writeText(link).catch(() => {});
    setCopiedCode(code);
    setTimeout(() => setCopiedCode(""), 2000);
  };

  const handleResendVerification = async () => {
    await resendVerification();
    setVerifyMsg("Verification email sent. Check your inbox, then click Refresh.");
  };

  const displayName =
    profile?.display_name || user?.displayName || user?.email || "there";
  const planName = billing?.subscription?.plan_name || "Free";
  const usage = billing?.usage || { rooms_created: 0, translated_characters: 0 };
  const ent = billing?.entitlements || {
    max_rooms_per_month: 5,
    max_translated_chars_per_month: 15000,
    max_participants_per_room: 4,
  };

  const roomPct = Math.min(
    100,
    Math.round((usage.rooms_created / Math.max(1, ent.max_rooms_per_month)) * 100)
  );
  const charPct = Math.min(
    100,
    Math.round(
      (usage.translated_characters /
        Math.max(1, ent.max_translated_chars_per_month)) *
        100
    )
  );

  return (
    <main className="container page-pad">
      {!user?.emailVerified && (
        <div className="alert warning banner-row">
          <div>
            <strong>Verify your email address</strong>
            <span className="muted" style={{ marginLeft: "8px" }}>
              {verifyMsg || "Please verify your email to keep your account secure."}
            </span>
          </div>
          <div className="actions">
            <button type="button" className="btn small" onClick={handleResendVerification}>
              Resend email
            </button>
            <button type="button" className="btn small" onClick={reloadUser}>
              Refresh status
            </button>
          </div>
        </div>
      )}

      <div className="page-head">
        <div>
          <div className="eyebrow">Dashboard</div>
          <h1>Welcome back, {displayName}</h1>
          <p className="muted">
            Create a multilingual room, join an active session, or review your monthly usage.
          </p>
        </div>

        <div className="actions">
          <Link to="/rooms/new" className="btn primary">
            <PlusCircle size={18} /> Create room
          </Link>
          <Link to="/history" className="btn">
            Transcripts
          </Link>
          <Link to="/settings" className="btn">
            <Settings size={18} /> Settings
          </Link>
        </div>
      </div>

      <div className="dashboard-grid">
        <section className="card">
          <div className="card-head">
            <h3>Join an existing room</h3>
          </div>
          <form onSubmit={handleQuickJoin} className="inline-join-form">
            <input
              value={joinCode}
              onChange={(e) => setJoinCode(e.target.value)}
              placeholder="Enter room code (e.g. RT-4F9K2M)"
              maxLength={16}
            />
            <button type="submit" className="btn primary">
              Join <ArrowRight size={16} />
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-head">
            <h3>Current subscription</h3>
            <span className="plan-pill">{planName.toUpperCase()}</span>
          </div>
          <p className="muted" style={{ marginBottom: "14px" }}>
            Up to {ent.max_participants_per_room} participants/room ·{" "}
            {ent.max_session_minutes || 30} min/session
          </p>
          <div className="actions">
            <Link to="/billing" className="btn small">
              <CreditCard size={15} /> Billing & usage
            </Link>
            {planName === "Free" && (
              <Link to="/pricing" className="btn primary small">
                Upgrade plan
              </Link>
            )}
          </div>
        </section>
      </div>

      <section className="card" style={{ marginTop: "20px" }}>
        <div className="card-head">
          <h3>Monthly usage ({usage.period || "Current month"})</h3>
        </div>
        <div className="usage-bars">
          <div>
            <div className="usage-label">
              <span>Rooms created</span>
              <strong>
                {usage.rooms_created} / {ent.max_rooms_per_month}
              </strong>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${roomPct}%` }} />
            </div>
          </div>

          <div>
            <div className="usage-label">
              <span>Translated characters</span>
              <strong>
                {usage.translated_characters.toLocaleString()} /{" "}
                {ent.max_translated_chars_per_month.toLocaleString()}
              </strong>
            </div>
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${charPct}%` }} />
            </div>
          </div>
        </div>
      </section>

      <section className="card" style={{ marginTop: "20px" }}>
        <div className="card-head">
          <h3>Recent rooms</h3>
          <Link to="/rooms/new" className="link-inline">
            + New room
          </Link>
        </div>

        {loading ? (
          <p className="muted">Loading your rooms...</p>
        ) : rooms.length === 0 ? (
          <div className="empty-box">
            <strong>No rooms yet</strong>
            <p className="muted">Create your first Roundtable room or join one with an invite code.</p>
            <Link to="/rooms/new" className="btn primary">
              Create your first room
            </Link>
          </div>
        ) : (
          <div className="rooms-list">
            {rooms.map((room) => (
              <div key={room.id} className="room-row">
                <div>
                  <div className="room-row-title">
                    <strong>{room.title}</strong>
                    <span className="code-chip">{room.code}</span>
                    {room.is_active ? (
                      <span className="status-badge ok">
                        <Radio size={12} /> Active
                      </span>
                    ) : (
                      <span className="status-badge muted">Ended</span>
                    )}
                  </div>
                  <div className="muted small-text">
                    <Users size={13} /> {room.active_participants} / {room.max_participants} connected
                    {room.is_owner ? " · Host" : " · Participant"}
                  </div>
                </div>

                <div className="actions">
                  <button
                    type="button"
                    className="btn small"
                    onClick={() => copyInvite(room.code)}
                  >
                    <Copy size={14} />{" "}
                    {copiedCode === room.code ? "Copied!" : "Copy invite"}
                  </button>
                  {room.is_active && (
                    <Link to={`/room/${room.code}`} className="btn primary small">
                      Enter room
                    </Link>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}
