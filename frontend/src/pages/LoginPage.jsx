import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

function formatAuthError(err) {
  const code = err?.code || "";
  if (code === "auth/invalid-credential" || code === "auth/wrong-password") {
    return "Incorrect email or password.";
  }
  if (code === "auth/user-not-found") {
    return "No account found with that email.";
  }
  if (code === "auth/too-many-requests") {
    return "Too many failed attempts. Please wait a moment and try again.";
  }
  return err?.message || "Could not sign in.";
}

export default function LoginPage() {
  const { user, isFirebaseConfigured, signInWithGoogle, loginWithEmail, resetPassword } =
    useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = location.state?.from?.pathname || "/dashboard";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [forgotMode, setForgotMode] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const isNativeApp = Boolean(window.Capacitor?.isNativePlatform?.());

  if (user) {
    return <Navigate to={from} replace />;
  }

  const handleGoogle = async () => {
    setError("");
    setNotice("");
    setLoading(true);
    try {
      await signInWithGoogle();
      navigate(from, { replace: true });
    } catch (err) {
      setError(formatAuthError(err));
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setNotice("");

    if (!email.trim()) {
      setError("Please enter your email address.");
      return;
    }

    setLoading(true);
    try {
      if (forgotMode) {
        await resetPassword(email.trim());
        setNotice("Password reset email sent. Check your inbox.");
      } else {
        if (!password) {
          setError("Please enter your password.");
          setLoading(false);
          return;
        }
        await loginWithEmail({ email: email.trim(), password });
        navigate(from, { replace: true });
      }
    } catch (err) {
      setError(formatAuthError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="page-center">
      <div className="card auth-card">
        <div className="eyebrow">Welcome back</div>
        <h1>{forgotMode ? "Reset your password" : "Log in to Roundtable"}</h1>
        <p className="muted">
          {forgotMode
            ? "Enter your account email and we will send a reset link."
            : "Access your dashboard, live rooms, and translation preferences."}
        </p>

        {!isFirebaseConfigured && (
          <div className="alert warning">
            Configure <code>frontend/.env</code> with Firebase keys to enable sign-in.
          </div>
        )}

        {!forgotMode && !isNativeApp && (
          <>
            <button
              type="button"
              className="btn full"
              onClick={handleGoogle}
              disabled={loading || !isFirebaseConfigured}
            >
              Continue with Google
            </button>
            <div className="divider-text"><span>or with email</span></div>
          </>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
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

          {!forgotMode && (
            <label className="field">
              <span>Password</span>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </label>
          )}

          {error && <div className="alert error">{error}</div>}
          {notice && <div className="alert success">{notice}</div>}

          <button
            type="submit"
            className="btn primary full"
            disabled={loading || !isFirebaseConfigured}
          >
            {loading
              ? "Please wait..."
              : forgotMode
              ? "Send reset link"
              : "Log in"}
          </button>
        </form>

        <div className="auth-footer-links">
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setForgotMode((m) => !m);
              setError("");
              setNotice("");
            }}
          >
            {forgotMode ? "Back to login" : "Forgot password?"}
          </button>
          <span className="muted">
            New here? <Link to="/signup">Create an account</Link>
          </span>
        </div>
      </div>
    </main>
  );
}
