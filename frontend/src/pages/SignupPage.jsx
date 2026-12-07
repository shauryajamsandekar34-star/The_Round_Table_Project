import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function formatSignupError(err) {
  const code = err?.code || "";
  if (code === "auth/email-already-in-use") {
    return "An account with this email already exists.";
  }
  if (code === "auth/weak-password") {
    return "Password must be at least 6 characters long.";
  }
  if (code === "auth/invalid-email") {
    return "Please enter a valid email address.";
  }
  return err?.message || "Could not create account.";
}

export default function SignupPage() {
  const { user, isFirebaseConfigured, signInWithGoogle, registerWithEmail } =
    useAuth();
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const isNativeApp = Boolean(window.Capacitor?.isNativePlatform?.());

  if (user) {
    return <Navigate to="/dashboard" replace />;
  }

  const handleGoogle = async () => {
    setError("");
    setLoading(true);
    try {
      await signInWithGoogle();
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(formatSignupError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");

    if (!name.trim()) {
      setError("Please enter your full name.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setLoading(true);
    try {
      await registerWithEmail({ name: name.trim(), email: email.trim(), password });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      setError(formatSignupError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="page-center">
      <div className="card auth-card">
        <div className="eyebrow">Get started free</div>
        <h1>Create your Roundtable account</h1>
        <p className="muted">
          Start hosting multilingual live-caption rooms in seconds.
        </p>

        {!isFirebaseConfigured && (
          <div className="alert warning">
            Configure <code>frontend/.env</code> with Firebase keys to enable registration.
          </div>
        )}

        {!isNativeApp && (
          <>
            <button
              type="button"
              className="btn full"
              onClick={handleGoogle}
              disabled={loading || !isFirebaseConfigured}
            >
              Continue with Google
            </button>

            <div className="divider-text"><span>or register with email</span></div>
          </>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
          <label className="field">
            <span>Full name</span>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Aarav Sharma"
              maxLength={80}
              required
            />
          </label>

          <label className="field">
            <span>Email address</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              required
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 6 characters"
              minLength={6}
              required
            />
          </label>

          {error && <div className="alert error">{error}</div>}

          <button
            type="submit"
            className="btn primary full"
            disabled={loading || !isFirebaseConfigured}
          >
            {loading ? "Creating account..." : "Create free account"}
          </button>
        </form>

        <div className="auth-footer-links">
          <span className="muted">
            Already have an account? <Link to="/login">Log in</Link>
          </span>
        </div>
      </div>
    </main>
  );
}
