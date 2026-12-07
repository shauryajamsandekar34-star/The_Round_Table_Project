import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { LANGUAGES } from "../config";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";
import { apiRequest } from "../lib/api";

export default function SettingsPage() {
  const { user, profile, refreshProfile, resendVerification, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();

  const [displayName, setDisplayName] = useState("");
  const [speakLang, setSpeakLang] = useState("en");
  const [captionLang, setCaptionLang] = useState("hi");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (profile) {
      setDisplayName(profile.display_name || "");
      setSpeakLang(profile.preferred_speak_lang || "en");
      setCaptionLang(profile.preferred_caption_lang || "hi");
    }
  }, [profile]);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setNotice("");
    setError("");
    try {
      await apiRequest("/api/auth/profile", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: displayName.trim(),
          preferred_speak_lang: speakLang,
          preferred_caption_lang: captionLang,
        }),
      });
      await refreshProfile();
      setNotice("Profile preferences saved.");
    } catch (err) {
      setError(err.message || "Could not update settings.");
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (
      !window.confirm(
        "Delete your Roundtable profile, rooms, and saved transcripts? This cannot be undone."
      )
    ) {
      return;
    }
    try {
      await apiRequest("/api/auth/account", { method: "DELETE" });
      await logout();
      navigate("/");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <main className="container page-pad narrow">
      <div className="eyebrow">Account</div>
      <h1>Profile & Settings</h1>

      <section className="card" style={{ marginTop: "20px" }}>
        <h3>Profile & Default Languages</h3>
        <form onSubmit={handleSave} className="form-stack" style={{ marginTop: "14px" }}>
          <label className="field">
            <span>Display name</span>
            <input
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              maxLength={80}
              required
            />
          </label>

          <label className="field">
            <span>Email</span>
            <input value={user?.email || ""} disabled />
          </label>

          <div className="two-col">
            <label className="field">
              <span>Default speaking language</span>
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
              <span>Default caption language</span>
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

          {notice && <div className="alert success">{notice}</div>}
          {error && <div className="alert error">{error}</div>}

          <div className="actions end">
            <button type="submit" className="btn primary" disabled={saving}>
              {saving ? "Saving..." : "Save changes"}
            </button>
          </div>
        </form>
      </section>

      <section className="card" style={{ marginTop: "20px" }}>
        <h3>Appearance & Security</h3>
        <div className="setting-row">
          <div>
            <strong>Color theme</strong>
            <p className="muted small-text">Currently using {theme} mode.</p>
          </div>
          <button type="button" className="btn" onClick={toggleTheme}>
            Switch to {theme === "dark" ? "Light" : "Dark"} mode
          </button>
        </div>

        <div className="setting-row">
          <div>
            <strong>Email verification</strong>
            <p className="muted small-text">
              {user?.emailVerified ? "Your email is verified." : "Not verified yet."}
            </p>
          </div>
          {!user?.emailVerified && (
            <button
              type="button"
              className="btn small"
              onClick={async () => {
                await resendVerification();
                setNotice("Verification email sent.");
              }}
            >
              Send verification email
            </button>
          )}
        </div>
      </section>

      <section className="card danger-zone" style={{ marginTop: "20px" }}>
        <h3>Data & Privacy</h3>
        <p className="muted small-text" style={{ marginBottom: "12px" }}>
          Remove your Roundtable account data, owned rooms, and transcripts permanently.
        </p>
        <button type="button" className="btn danger" onClick={handleDeleteAccount}>
          Delete Roundtable data
        </button>
      </section>
    </main>
  );
}
