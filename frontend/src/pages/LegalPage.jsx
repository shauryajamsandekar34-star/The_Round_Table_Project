import { Link } from "react-router-dom";

const LEGAL_DOCS = {
  privacy: {
    eyebrow: "Privacy Policy",
    title: "How Roundtable Handles Your Data",
    updated: "Last updated: December 7, 2026",
    sections: [
      {
        heading: "1. Account & Identity Information",
        body: "When you sign up using Google or Email/Password via Firebase Authentication, we store your Firebase UID, email address, display name, and preferred speaking/caption languages to authenticate your sessions and manage your subscription.",
      },
      {
        heading: "2. Live Audio, Captions & Transcripts",
        body: "By default, Roundtable does NOT permanently store spoken conversations. Captions are translated in real time and delivered only to active participants in the room. Transcripts are saved to our database only when a Pro or Team host explicitly enables opt-in transcript saving for a room.",
      },
      {
        heading: "3. Third-Party Subprocessors",
        body: "Live speech and caption text may be processed by configured cloud translation and speech-to-text providers (such as Microsoft Azure AI Translator, Google Cloud / Gemini, or MyMemory) strictly to deliver real-time translations. Payment processing is handled via Razorpay; Roundtable never stores card numbers or CVV details.",
      },
      {
        heading: "4. Data Retention & Deletion",
        body: "Hosts can delete saved room transcripts at any time from the Transcripts page. You can also permanently delete your Roundtable account, owned rooms, and transcripts from Profile & Settings.",
      },
    ],
  },
  terms: {
    eyebrow: "Terms of Service",
    title: "Roundtable Terms of Service",
    updated: "Last updated: December 7, 2026",
    sections: [
      {
        heading: "1. Acceptable Use",
        body: "You agree to use Roundtable responsibly for lawful communication, classrooms, meetings, and events. Do not attempt to bypass room locks, abuse rate limits, scrape endpoints, or transmit harmful or unlawful content.",
      },
      {
        heading: "2. Accounts & Room Host Responsibilities",
        body: "Room hosts are responsible for informing participants when opt-in transcript recording is enabled, obtaining any required consent under local laws, and moderating room access.",
      },
      {
        heading: "3. Service Availability & Translation Accuracy",
        body: "Real-time speech recognition and automated translation are provided on an 'as-is' basis. While we strive for high accuracy and low latency, Roundtable is not certified for medical, legal, or emergency life-safety interpretation.",
      },
      {
        heading: "4. Plan Limits & Fair Usage",
        body: "Each plan (Free, Pro, Team) enforces monthly room quotas, participant capacity, session duration limits, and monthly translated-character caps on our servers.",
      },
    ],
  },
  refund: {
    eyebrow: "Cancellation & Refund Policy",
    title: "Subscription Billing & Refunds",
    updated: "Last updated: December 7, 2026",
    sections: [
      {
        heading: "1. Sandbox / Test Mode Notice",
        body: "During beta testing, checkout runs in Razorpay Test / Sandbox Mode and no real money is charged.",
      },
      {
        heading: "2. Subscription Cancellation",
        body: "You may cancel your paid Pro or Team subscription at any time from the Billing & Usage page. Cancellations take effect at the end of your current 30-day billing period, and you retain paid features until that date.",
      },
      {
        heading: "3. Refund Eligibility",
        body: "Once live billing is enabled, duplicate charges or accidental renewals reported within 7 days of billing are eligible for a full refund back to the original payment method within 5–7 business days via Razorpay.",
      },
      {
        heading: "4. Contact Support",
        body: "For billing inquiries or refund requests, visit our Help & Support page with your account email and payment reference ID.",
      },
    ],
  },
};

export default function LegalPage({ docType }) {
  const doc = LEGAL_DOCS[docType] || LEGAL_DOCS.privacy;

  return (
    <main className="container page-pad narrow">
      <div className="eyebrow">{doc.eyebrow}</div>
      <h1>{doc.title}</h1>
      <p className="muted small-text">{doc.updated}</p>

      <div className="form-stack" style={{ marginTop: "24px" }}>
        {doc.sections.map((section) => (
          <section key={section.heading} className="card">
            <h3>{section.heading}</h3>
            <p className="muted" style={{ marginBottom: 0, marginTop: "8px" }}>
              {section.body}
            </p>
          </section>
        ))}
      </div>

      <div className="actions" style={{ marginTop: "24px" }}>
        <Link to="/privacy" className="btn small">Privacy Policy</Link>
        <Link to="/terms" className="btn small">Terms of Service</Link>
        <Link to="/refund-policy" className="btn small">Refund Policy</Link>
        <Link to="/support" className="btn small">Help & Support</Link>
      </div>
    </main>
  );
}
