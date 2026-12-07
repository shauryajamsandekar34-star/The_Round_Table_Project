import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, FileText, Search, Trash2 } from "lucide-react";
import { getLanguage } from "../config";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export default function TranscriptHistoryPage() {
  const { profile } = useAuth();
  const [rooms, setRooms] = useState([]);
  const [selectedRoom, setSelectedRoom] = useState(null);
  const [entries, setEntries] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [loadingRooms, setLoadingRooms] = useState(true);
  const [loadingEntries, setLoadingEntries] = useState(false);
  const [error, setError] = useState("");

  const planCode = profile?.subscription?.plan_code || "free";
  const canExport = planCode === "pro" || planCode === "team";

  useEffect(() => {
    setLoadingRooms(true);
    apiRequest("/api/rooms")
      .then((res) => {
        const list = res.rooms || [];
        setRooms(list);
        const firstSaved = list.find((r) => r.save_transcripts) || list[0] || null;
        if (firstSaved) setSelectedRoom(firstSaved);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoadingRooms(false));
  }, []);

  const loadTranscripts = async (room, query = "") => {
    if (!room || !canExport) return;
    setLoadingEntries(true);
    setError("");
    try {
      const res = await apiRequest(
        `/api/rooms/${encodeURIComponent(room.code)}/transcripts?q=${encodeURIComponent(query)}`
      );
      setEntries(res.entries || []);
    } catch (err) {
      setEntries([]);
      setError(err.message);
    } finally {
      setLoadingEntries(false);
    }
  };

  useEffect(() => {
    if (selectedRoom && canExport) {
      loadTranscripts(selectedRoom, "");
    }
  }, [selectedRoom, canExport]);

  const handleSearch = (e) => {
    e.preventDefault();
    if (selectedRoom) loadTranscripts(selectedRoom, searchQuery);
  };

  const handleDownload = async (format) => {
    if (!selectedRoom) return;
    try {
      const res = await apiRequest(
        `/api/rooms/${encodeURIComponent(selectedRoom.code)}/transcripts?format=${format}`,
        { rawResponse: true }
      );
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${selectedRoom.code}-transcript.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async () => {
    if (!selectedRoom) return;
    if (!window.confirm(`Delete all saved transcripts for ${selectedRoom.code}?`)) return;
    try {
      await apiRequest(`/api/rooms/${encodeURIComponent(selectedRoom.code)}/transcripts`, {
        method: "DELETE",
      });
      setEntries([]);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <main className="container page-pad">
      <div className="page-head">
        <div>
          <div className="eyebrow">Archive</div>
          <h1>Saved Transcripts & Search</h1>
          <p className="muted">
            Browse, search, download, or delete opt-in transcripts from your rooms.
          </p>
        </div>
        {!canExport && (
          <Link to="/pricing" className="btn primary">
            Upgrade to Pro to export
          </Link>
        )}
      </div>

      {!canExport && (
        <div className="alert warning" style={{ marginBottom: "18px" }}>
          Saved transcript history and TXT/Markdown export require the Pro or Team plan.
        </div>
      )}

      {error && <div className="alert error" style={{ marginBottom: "18px" }}>{error}</div>}

      <div className="history-grid">
        <aside className="card">
          <h3>Your rooms</h3>
          {loadingRooms ? (
            <p className="muted">Loading rooms...</p>
          ) : rooms.length === 0 ? (
            <p className="muted">No rooms found yet.</p>
          ) : (
            <div className="history-room-list">
              {rooms.map((room) => (
                <button
                  key={room.id}
                  type="button"
                  className={`history-room-btn ${
                    selectedRoom?.code === room.code ? "active" : ""
                  }`}
                  onClick={() => {
                    setSelectedRoom(room);
                    setSearchQuery("");
                  }}
                >
                  <div>
                    <strong>{room.title}</strong>
                    <small className="muted">
                      {room.code} · {room.save_transcripts ? "Saved" : "Not recorded"}
                    </small>
                  </div>
                  <FileText size={16} />
                </button>
              ))}
            </div>
          )}
        </aside>

        <section className="card">
          {!selectedRoom ? (
            <div className="empty-box">
              <p className="muted">Select a room on the left to view its transcript.</p>
            </div>
          ) : (
            <>
              <div className="page-head" style={{ marginBottom: "14px" }}>
                <div>
                  <h3>
                    {selectedRoom.title} <span className="code-chip">{selectedRoom.code}</span>
                  </h3>
                  <small className="muted">
                    {selectedRoom.save_transcripts
                      ? "Opt-in recording enabled"
                      : "Transcript saving was not enabled for this room"}
                  </small>
                </div>

                {canExport && (
                  <div className="actions">
                    <button
                      type="button"
                      className="btn small"
                      onClick={() => handleDownload("txt")}
                      disabled={entries.length === 0}
                    >
                      <Download size={14} /> .TXT
                    </button>
                    <button
                      type="button"
                      className="btn small"
                      onClick={() => handleDownload("md")}
                      disabled={entries.length === 0}
                    >
                      <Download size={14} /> .MD
                    </button>
                    {selectedRoom.is_owner && entries.length > 0 && (
                      <button
                        type="button"
                        className="btn small danger"
                        onClick={handleDelete}
                      >
                        <Trash2 size={14} /> Delete
                      </button>
                    )}
                  </div>
                )}
              </div>

              {canExport && (
                <form onSubmit={handleSearch} className="inline-join-form" style={{ marginBottom: "16px" }}>
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search transcript text..."
                  />
                  <button type="submit" className="btn primary small">
                    <Search size={15} /> Search
                  </button>
                </form>
              )}

              {loadingEntries ? (
                <p className="muted">Loading transcript entries...</p>
              ) : entries.length === 0 ? (
                <div className="empty-box">
                  <strong>No transcript entries found</strong>
                  <p className="muted">
                    {selectedRoom.save_transcripts
                      ? "No spoken captions match this filter yet."
                      : "Create a room with 'Save session transcript' enabled on Pro or Team."}
                  </p>
                </div>
              ) : (
                <div className="transcript-entries">
                  {entries.map((entry) => (
                    <div key={entry.id} className="transcript-entry">
                      <div className="transcript-entry-meta">
                        <span className="speaker">{entry.speaker_name}</span>
                        <span className="muted small-text">
                          {getLanguage(entry.source_language).label} ·{" "}
                          {new Date(entry.created_at).toLocaleTimeString()}
                        </span>
                      </div>
                      <p>{entry.original_text}</p>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </main>
  );
}
