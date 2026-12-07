import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PlusCircle,
  Settings,
  Sun,
  UserCheck,
  X,
  CreditCard,
  HelpCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useTheme } from "../context/ThemeContext";

export default function Navbar() {
  const { user, profile, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const displayName =
    profile?.display_name || user?.displayName || user?.email || "Account";
  const initials = displayName
    .split(" ")
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  const handleLogout = async () => {
    setMenuOpen(false);
    setMobileOpen(false);
    await logout();
    navigate("/");
  };

  return (
    <header className="navbar">
      <div className="container navbar-inner">
        <Link to={user ? "/dashboard" : "/"} className="brand">
          <img src="/logo.png" alt="Roundtable logo" className="brand-logo" />
          <span>Roundtable</span>
        </Link>

        <nav className="nav-links" aria-label="Primary navigation">
          {!user ? (
            <>
              <a href="/#how">How it works</a>
              <a href="/#languages">Languages</a>
              <Link to="/pricing">Pricing</Link>
              <Link to="/support">Support</Link>
            </>
          ) : (
            <>
              <NavLink to="/dashboard">Dashboard</NavLink>
              <NavLink to="/rooms/new">New room</NavLink>
              <NavLink to="/join">Join</NavLink>
              <NavLink to="/history">Transcripts</NavLink>
              <NavLink to="/pricing">Pricing</NavLink>
              <NavLink to="/billing">Billing</NavLink>
              <NavLink to="/support">Help</NavLink>
            </>
          )}
        </nav>

        <div className="navbar-actions">
          <button
            type="button"
            className="icon-btn"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>

          {!user ? (
            <div className="auth-nav-buttons">
              <Link to="/login" className="btn ghost">
                Log in
              </Link>
              <Link to="/signup" className="btn primary">
                Get started
              </Link>
            </div>
          ) : (
            <div className="profile-menu-wrap">
              <button
                type="button"
                className="avatar-btn"
                onClick={() => setMenuOpen((o) => !o)}
                aria-label="Account menu"
              >
                {user.photoURL ? (
                  <img src={user.photoURL} alt={displayName} />
                ) : (
                  <span>{initials}</span>
                )}
              </button>

              {menuOpen && (
                <div className="dropdown-card" role="menu">
                  <div className="dropdown-user">
                    <strong>{displayName}</strong>
                    <small>{user.email}</small>
                    <span className="plan-pill">
                      {(profile?.subscription?.plan_code || "free").toUpperCase()} PLAN
                    </span>
                  </div>

                  <div className="dropdown-divider" />

                  <Link
                    to="/dashboard"
                    className="dropdown-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <LayoutDashboard size={16} /> Dashboard
                  </Link>
                  <Link
                    to="/rooms/new"
                    className="dropdown-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <PlusCircle size={16} /> Create room
                  </Link>
                  <Link
                    to="/settings"
                    className="dropdown-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <Settings size={16} /> Profile & Settings
                  </Link>
                  <Link
                    to="/billing"
                    className="dropdown-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <CreditCard size={16} /> Billing & Usage
                  </Link>
                  <Link
                    to="/support"
                    className="dropdown-item"
                    onClick={() => setMenuOpen(false)}
                  >
                    <HelpCircle size={16} /> Help & Support
                  </Link>

                  <div className="dropdown-divider" />

                  <button
                    type="button"
                    className="dropdown-item danger"
                    onClick={handleLogout}
                  >
                    <LogOut size={16} /> Sign out
                  </button>
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            className="icon-btn mobile-only"
            onClick={() => setMobileOpen((o) => !o)}
            aria-label="Toggle menu"
          >
            {mobileOpen ? <X size={20} /> : <Menu size={20} />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="mobile-drawer">
          {!user ? (
            <>
              <Link to="/" onClick={() => setMobileOpen(false)}>Home</Link>
              <Link to="/pricing" onClick={() => setMobileOpen(false)}>Pricing</Link>
              <Link to="/support" onClick={() => setMobileOpen(false)}>Help & Support</Link>
              <Link to="/login" onClick={() => setMobileOpen(false)}>Log in</Link>
              <Link to="/signup" className="btn primary" onClick={() => setMobileOpen(false)}>
                Create free account
              </Link>
            </>
          ) : (
            <>
              <Link to="/dashboard" onClick={() => setMobileOpen(false)}>Dashboard</Link>
              <Link to="/rooms/new" onClick={() => setMobileOpen(false)}>Create room</Link>
              <Link to="/join" onClick={() => setMobileOpen(false)}>Join room</Link>
              <Link to="/history" onClick={() => setMobileOpen(false)}>Transcripts</Link>
              <Link to="/pricing" onClick={() => setMobileOpen(false)}>Pricing</Link>
              <Link to="/billing" onClick={() => setMobileOpen(false)}>Billing & Usage</Link>
              <Link to="/settings" onClick={() => setMobileOpen(false)}>Profile & Settings</Link>
              <Link to="/support" onClick={() => setMobileOpen(false)}>Help & Support</Link>
              <button type="button" className="btn danger" onClick={handleLogout}>
                <UserCheck size={16} /> Sign out
              </button>
            </>
          )}
        </div>
      )}
    </header>
  );
}
