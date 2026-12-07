import { Link } from "react-router-dom";

export default function SupportPage() {
  return (
    <main className="container page-pad narrow">
      <div className="eyebrow">Help & Support</div>
      <h1>Troubleshooting & Documentation</h1>
      <p className="muted">
        Everything you need to run smooth multilingual sessions on Roundtable.
      </p>

      <section className="card" style={{ marginTop: "22px" }}>
        <h3>Browser Speech Recognition Requirements</h3>
        <ul className="bullet-list">
          <li>
            <strong>Recommended browsers:</strong> Google Chrome or Microsoft Edge (desktop or Android) support real-time browser speech recognition (`SpeechRecognition`).
          </li>
          <li>
            <strong>HTTPS required in production:</strong> Microphone permissions and SpeechRecognition require `https://` in deployed environments (`localhost` works automatically in development).
          </li>
          <li>
            <strong>Using Safari or Firefox:</strong> You can join any room, read live translated captions, send reactions, and use the built-in text caption composer.
          </li>
        </ul>
      </section>

      <section className="card" style={{ marginTop: "18px" }}>
        <h3>Common Issues</h3>
        <div className="faq-list" style={{ marginTop: "12px" }}>
          <details className="faq-item" open>
            <summary>Microphone turns on, but no captions appear</summary>
            <p>
              Verify that the speaking language selected under <strong>I speak</strong> matches the language you are speaking, and confirm your browser microphone permission is allowed in the address bar.
            </p>
          </details>
          <details className="faq-item">
            <summary>A caption shows &ldquo;Translation unavailable&rdquo;</summary>
            <p>
              Roundtable shows the original text rather than hiding the message if the translation provider times out or the host's monthly character quota is reached. Check your monthly usage in <Link to="/billing">Billing & Usage</Link>.
            </p>
          </details>
          <details className="faq-item">
            <summary>Participants cannot join a room</summary>
            <p>
              Make sure the room has not been locked or ended by the host, and check the participant capacity limit for the host's subscription plan.
            </p>
          </details>
        </div>
      </section>
    </main>
  );
}
