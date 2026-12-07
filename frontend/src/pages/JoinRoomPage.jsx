import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { LANGUAGES } from "../config";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

export default function JoinRoomPage() {
  const { code: urlCode } = useParams();
  const { profile, user } = useAuth();
  const navigate = useNavigate();

  const [roomCode, setRoomCode] = useState((urlCode || "").toUpperCase());
  const [displayName, setDisplayName] = useState(
    profile?.display_name || user?.displayName || ""
  );
  const [speakLang, setSpeakLang] = useState(
    profile?.preferred_speak_lang || "en"
  );
  const [captionLang, setCaptionLang] = useState(
    profile?.preferred_caption_lang || "hi"
  );
  const [roomMeta, setRoomMeta] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (profile?.display_name && !displayName) {
      setDisplayName(profile.display_name);
    }
    if (profile?.preferred_speak_lang) {
      setSpeakLang(profile.preferred_speak_lang);
    }
    if (profile?.preferred_caption_lang) {
      setCaptionLang(profile.preferred_caption_lang);
    }
  }, [profile]);

  useEffect(() => {
    if (!urlCode) return;
    apiRequest(`/api/rooms/${encodeURIComponent(urlCode.toUpperCase())}`)
      .then(setRoomMeta)
      .catch((err) => setError(err.message));
  }, [urlCode]);

  const handleJoin = async (e) => {
    e.preventDefault();
    setError("");
    const cleanCode = roomCode.trim().toUpperCase();
    if (!cleanCode || !displayName.trim()) {
      setError("Enter both your display name and room code.");
      return;
    }

    setLoading(true);
    try {
      const meta = await apiRequest(`/api/rooms/${encodeURIComponent(cleanCode)}`);
      if (!meta.is_active) {
        setError("This room session has ended.");
        setLoading(false);
        return;
      }
      if (meta.is_locked && !meta.is_owner) {
        setError("This room is currently locked by the host.");
        setLoading(false);
        return;
      }
      navigate(`/room/${encodeURIComponent(cleanCode)}`, {
        state: {
          displayName: displayName.trim(),
          speakLang,
          captionLang,
        },
      });
    } catch (err) {
      setError(err.message || "Could not verify room.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="page-center">
      <div className="card form-card">
        <div className="eyebrow">Join a conversation</div>
        <h1>{roomMeta ? roomMeta.title : "Enter a Roundtable room"}</h1>
        <p className="muted">
          Choose the language you speak and the language you want to read.
        </p>

        <form onSubmit={handleJoin} className="form-stack">
          <label className="field">
            <span>Display name</span>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Your name"
              maxLength={40}
              required
            />
          </label>

          <label className="field">
            <span>Room code</span>
            <input
              value={roomCode}
              onChange={(e) => setRoomCode(e.target.value.toUpperCase())}
              placeholder="RT-4F9K2M"
              maxLength={16}
              required
            />
          </label>

          <div className="two-col">
            <label className="field">
              <span>I speak</span>
              <select
                value={speakLang}
                onChange={(e) => setSpeakLang(e.target.value)}
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.native})
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              <span>Show captions in</span>
              <select
                value={captionLang}
                onChange={(e) => setCaptionLang(e.target.value)}
              >
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.native})
                  </option>
                ))}
              </select>
            </label>
          </div>

          {error && <div className="alert error">{error}</div>}

          <div className="actions end">
            <Link to="/dashboard" className="btn">Cancel</Link>
            <button type="submit" className="btn primary" disabled={loading}>
              {loading ? "Checking room..." : "Enter room"}
            </button>
          </div>
        </form>
      </div>
    </main>
  );
}
