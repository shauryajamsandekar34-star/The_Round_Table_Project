import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export default function CreateRoomPage() {
  const { profile } = useAuth();
  const navigate = useNavigate();

  const [title, setTitle] = useState("Multilingual Roundtable");
  const [saveTranscripts, setSaveTranscripts] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const planCode = profile?.subscription?.plan_code || "free";
  const canSaveTranscripts = planCode === "pro" || planCode === "team";

  const handleCreate = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const room = await apiRequest("/api/rooms", {
        method: "POST",
        body: JSON.stringify({
          title: title.trim() || "Roundtable Room",
          save_transcripts: canSaveTranscripts ? saveTranscripts : false,
        }),
      });
      navigate(`/room/${room.code}`);
    } catch (err) {
      setError(err.message || "Could not create room.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="page-center">
      <div className="card form-card">
        <div className="eyebrow">Host a session</div>
        <h1>Create a new room</h1>
        <p className="muted">
          Roundtable generates a unique room code and enforces your plan's participant capacity automatically.
        </p>

        <form onSubmit={handleCreate} className="form-stack">
          <label className="field">
            <span>Room name</span>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Weekly Product Sync"
              maxLength={120}
              required
            />
          </label>

          <label className="checkbox-card">
            <input
              type="checkbox"
              checked={saveTranscripts}
              disabled={!canSaveTranscripts}
              onChange={(e) => setSaveTranscripts(e.target.checked)}
            />
            <div>
              <strong>Save session transcript (opt-in)</strong>
              <p className="muted small-text">
                {canSaveTranscripts
                  ? "Allows participants and host to search and download TXT/Markdown transcripts."
                  : "Available on Pro and Team plans. Upgrade to enable transcript saving."}
              </p>
            </div>
          </label>

          {error && <div className="alert error">{error}</div>}

          <div className="actions end">
            <Link to="/dashboard" className="btn">Cancel</Link>
            <button type="submit" className="btn primary" disabled={loading}>
              {loading ? "Creating..." : "Create & enter room"}
            </button>
          </div>
        </form>
      </div>
    </main>
  );
}
