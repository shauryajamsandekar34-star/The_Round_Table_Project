import { Link } from "react-router-dom";

export default function Footer() {
  return (
    <footer className="footer">
      <div className="container footer-inner">
        <div>
          <div className="brand">
            <img src="/logo.png" alt="Roundtable logo" className="brand-logo" />
            <span>Roundtable</span>
          </div>
          <p className="muted" style={{ maxWidth: "360px", marginTop: "10px" }}>
            Real-time multilingual captions and translations for classrooms, international teams, and accessible group conversations.
          </p>
        </div>

        <div className="footer-cols">
          <div>
            <h4>Product</h4>
            <Link to="/pricing">Pricing</Link>
            <Link to="/join">Join a room</Link>
            <Link to="/rooms/new">Create a room</Link>
          </div>
          <div>
            <h4>Support</h4>
            <Link to="/support">Help & FAQ</Link>
            <Link to="/login">Log in</Link>
            <Link to="/signup">Create account</Link>
          </div>
          <div>
            <h4>Legal</h4>
            <Link to="/privacy">Privacy Policy</Link>
            <Link to="/terms">Terms of Service</Link>
            <Link to="/refund-policy">Refund Policy</Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
