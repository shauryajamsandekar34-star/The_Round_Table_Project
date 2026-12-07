import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Globe2,
  Mic,
  ShieldCheck,
  Sparkles,
  Users,
  Zap,
} from "lucide-react";
import { LANGUAGES } from "../config";
import { useAuth } from "../context/AuthContext";
import Footer from "../components/Footer";

const FAQS = [
  {
    q: "How does Roundtable handle multiple languages at once?",
    a: "Each speaker chooses their speaking language while every listener independently selects their preferred caption language. Roundtable translates once per unique target language in the room and delivers personalized captions in real time.",
  },
  {
    q: "Which browsers support live speech captions?",
    a: "Live speech recognition works best in desktop and Android Chromium browsers (Google Chrome, Microsoft Edge). Participants on other browsers can still join rooms, read live translations, and send reactions.",
  },
  {
    q: "Are my conversations stored permanently?",
    a: "By default, Roundtable does not save conversation transcripts. Pro and Team hosts can explicitly opt in to saving transcripts per room and can export or delete them at any time.",
  },
  {
    q: "Can I start for free before upgrading?",
    a: "Yes. The Free plan includes up to 5 rooms per month, 4 participants per room, and 15,000 translated characters every month without adding a card.",
  },
];

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="page-stack">
      <section className="hero container">
        <div>
          <div className="eyebrow">Real-time multilingual conversations</div>
          <div className="rule" />
          <h1>One conversation. Every participant in their own language.</h1>
          <p className="hero-copy">
            Roundtable connects speakers and listeners in a shared live-caption room. Speak naturally in English or regional Indian languages while teammates, students, or guests read instant translations in theirs.
          </p>

          <div className="actions">
            <Link to={user ? "/dashboard" : "/signup"} className="btn primary large">
              {user ? "Open dashboard" : "Start free"}
            </Link>
            <a href="#how" className="btn large">
              See how it works
            </a>
          </div>

          <small className="hero-note">
            Free plan included · Chrome & Edge live speech · 8 languages supported
          </small>
        </div>

        <div className="demo panel">
          <div className="panel-head">
            <span>Live room · RT-4821</span>
            <span className="status-badge ok">Connected</span>
          </div>
          <div className="demo-body">
            <div className="caption-demo">
              <div className="speaker">Aarav · Speaking English</div>
              <p>Good morning everyone, let's review the project timeline today.</p>
            </div>
            <div className="caption-demo">
              <div className="speaker">Priya · Reading Hindi</div>
              <p>सुप्रभात सभी को, आइए आज प्रोजेक्ट की समयरेखा की समीक्षा करें।</p>
            </div>
            <div className="caption-demo">
              <div className="speaker">Rohan · Reading Marathi</div>
              <p>सर्वांना सुप्रभात, आज आपण प्रकल्पाच्या वेळापत्रकाचा आढावा घेऊया.</p>
            </div>
            <div className="caption-demo">
              <div className="speaker">Room reactions</div>
              <p className="muted">👍 👏 ❤️ 🎉</p>
            </div>
          </div>
        </div>
      </section>

      <section className="section" id="how">
        <div className="container">
          <div className="section-heading">
            <div className="eyebrow">How it works</div>
            <h2>Built for live classrooms, meetings, and communities.</h2>
            <p>
              No single shared microphone required. Everyone joins from their own device, picks what they speak and read, and sees both original and translated captions side by side.
            </p>
          </div>

          <div className="cards-grid">
            <article className="card">
              <div className="card-icon"><Mic size={20} /></div>
              <h3>1. Speak from your device</h3>
              <p>Each participant captures clean audio on their own laptop or phone with echo cancellation and noise suppression.</p>
            </article>
            <article className="card">
              <div className="card-icon"><Zap size={20} /></div>
              <h3>2. Low-latency translation</h3>
              <p>Captions are deduplicated and translated concurrently per unique language in the room so conversations never stall.</p>
            </article>
            <article className="card">
              <div className="card-icon"><Users size={20} /></div>
              <h3>3. Personalized live feed</h3>
              <p>Every attendee reads captions in their preferred language and can expand the original text at any time.</p>
            </article>
          </div>
        </div>
      </section>

      <section className="section alt" id="features">
        <div className="container">
          <div className="section-heading">
            <div className="eyebrow">Production-ready features</div>
            <h2>Everything required to run reliable multilingual rooms.</h2>
          </div>

          <div className="cards-grid">
            <article className="card">
              <div className="card-icon"><ShieldCheck size={20} /></div>
              <h3>Authenticated & moderated rooms</h3>
              <p>Firebase-verified accounts, host room locking, capacity limits, and one-click participant removal.</p>
            </article>
            <article className="card">
              <div className="card-icon"><Sparkles size={20} /></div>
              <h3>Accessible caption controls</h3>
              <p>Adjustable caption text sizes, dark and light themes, clear original vs. translated badges, and auto-reconnect.</p>
            </article>
            <article className="card">
              <div className="card-icon"><Globe2 size={20} /></div>
              <h3>Opt-in transcript exports</h3>
              <p>Pro and Team hosts can capture session transcripts with consent and export clean TXT or Markdown notes.</p>
            </article>
          </div>
        </div>
      </section>

      <section className="section" id="languages">
        <div className="container">
          <div className="section-heading">
            <div className="eyebrow">Supported languages</div>
            <h2>Speak and read across 8 languages seamlessly.</h2>
          </div>

          <div className="language-pills">
            {LANGUAGES.map((lang) => (
              <div key={lang.code} className="lang-pill">
                <strong>{lang.label}</strong>
                <span>{lang.native}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section alt">
        <div className="container">
          <div className="section-heading">
            <div className="eyebrow">Simple pricing</div>
            <h2>Start free, upgrade as your rooms grow.</h2>
          </div>

          <div className="cards-grid">
            <div className="card">
              <h3>Free</h3>
              <div className="price-tag">₹0<span>/month</span></div>
              <ul className="check-list">
                <li><CheckCircle2 size={16} /> 5 rooms / month</li>
                <li><CheckCircle2 size={16} /> Up to 4 participants</li>
                <li><CheckCircle2 size={16} /> 15,000 translated chars</li>
              </ul>
              <Link to="/signup" className="btn full">Get started</Link>
            </div>
            <div className="card highlighted">
              <h3>Pro</h3>
              <div className="price-tag">₹499<span>/month</span></div>
              <ul className="check-list">
                <li><CheckCircle2 size={16} /> 100 rooms / month</li>
                <li><CheckCircle2 size={16} /> Up to 15 participants</li>
                <li><CheckCircle2 size={16} /> Transcript export & 500k chars</li>
              </ul>
              <Link to="/pricing" className="btn primary full">Explore Pro</Link>
            </div>
            <div className="card">
              <h3>Team</h3>
              <div className="price-tag">₹1,999<span>/month</span></div>
              <ul className="check-list">
                <li><CheckCircle2 size={16} /> 500 rooms / month</li>
                <li><CheckCircle2 size={16} /> Up to 50 participants</li>
                <li><CheckCircle2 size={16} /> 2.5M translated chars</li>
              </ul>
              <Link to="/pricing" className="btn full">View Team plan</Link>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-heading">
            <div className="eyebrow">FAQ</div>
            <h2>Common questions</h2>
          </div>

          <div className="faq-list">
            {FAQS.map((item) => (
              <details key={item.q} className="faq-item">
                <summary>{item.q}</summary>
                <p>{item.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <Footer />
    </div>
  );
}
