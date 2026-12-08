import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CheckCircle2, ShieldAlert } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../lib/api";

function loadRazorpayScript() {
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise((resolve) => {
    const existing = document.querySelector(
      'script[src="https://checkout.razorpay.com/v1/checkout.js"]'
    );
    if (existing) {
      existing.addEventListener("load", () => resolve(true), { once: true });
      existing.addEventListener("error", () => resolve(false), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export default function PricingPage() {
  const { user, profile, refreshProfile } = useAuth();
  const navigate = useNavigate();

  const [plans, setPlans] = useState([]);
  const [currency, setCurrency] = useState("INR");
  const [loadingPlan, setLoadingPlan] = useState("");
  const [sandboxOrder, setSandboxOrder] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    apiRequest("/api/billing/plans")
      .then((res) => setPlans(res.plans || []))
      .catch(() => {});
  }, []);

  const currentPlan = profile?.subscription?.plan_code || "free";

  const startCheckout = async (planCode) => {
    setError("");
    setSuccess("");
    if (!user) {
      navigate("/signup");
      return;
    }
    if (planCode === "free") {
      navigate("/billing");
      return;
    }

    setLoadingPlan(planCode);
    try {
      const order = await apiRequest("/api/billing/checkout", {
        method: "POST",
        body: JSON.stringify({ plan_code: planCode }),
      });

      if (order.sandbox_simulated) {
        setSandboxOrder(order);
      } else {
        const loaded = await loadRazorpayScript();
        if (!loaded || !window.Razorpay) {
          throw new Error("Could not load Razorpay Checkout script. Check your network.");
        }
        const rzp = new window.Razorpay({
          key: order.key_id,
          amount: order.amount_paise,
          currency: order.currency,
          name: "Roundtable",
          description: `${order.plan_name} Plan (Test Mode)`,
          order_id: order.order_id,
          prefill: {
            name: profile?.display_name || user?.displayName || "",
            email: user?.email || "",
          },
          handler: async (resp) => {
            try {
              await apiRequest("/api/billing/verify", {
                method: "POST",
                body: JSON.stringify({
                  plan_code: order.plan_code,
                  order_id: resp.razorpay_order_id,
                  payment_id: resp.razorpay_payment_id,
                  signature: resp.razorpay_signature,
                }),
              });
              await refreshProfile();
              setSuccess(`Upgraded to ${order.plan_name} plan in Test Mode.`);
            } catch (verifyErr) {
              setError(verifyErr.message || "Payment verification failed.");
            }
          },
        });
        rzp.on("payment.failed", (resp) => {
          setError(
            resp?.error?.description || "Payment was cancelled or failed."
          );
        });
        rzp.open();
      }
    } catch (err) {
      setError(err.message || "Could not start checkout.");
    } finally {
      setLoadingPlan("");
    }
  };

  const confirmSandboxPayment = async () => {
    if (!sandboxOrder) return;
    setLoadingPlan(sandboxOrder.plan_code);
    try {
      const paymentId = `pay_sandbox_${Date.now()}`;
      const signature = `sandbox_sig_${sandboxOrder.order_id}_${paymentId}`;
      await apiRequest("/api/billing/verify", {
        method: "POST",
        body: JSON.stringify({
          plan_code: sandboxOrder.plan_code,
          order_id: sandboxOrder.order_id,
          payment_id: paymentId,
          signature,
        }),
      });
      await refreshProfile();
      setSuccess(`Upgraded to ${sandboxOrder.plan_name} plan (Sandbox Test Mode).`);
      setSandboxOrder(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingPlan("");
    }
  };

  return (
    <main className="container page-pad">
      <div className="page-head">
        <div>
          <div className="eyebrow">Pricing</div>
          <h1>Simple plans that scale with your conversations</h1>
          <p className="muted">
            All paid plans currently run in Razorpay Test / Sandbox Mode. No real charges are made.
          </p>
        </div>

        <div className="currency-toggle">
          <button
            type="button"
            className={`btn small ${currency === "INR" ? "primary" : ""}`}
            onClick={() => setCurrency("INR")}
          >
            INR (₹)
          </button>
          <button
            type="button"
            className={`btn small ${currency === "USD" ? "primary" : ""}`}
            onClick={() => setCurrency("USD")}
          >
            USD ($)
          </button>
        </div>
      </div>

      <div className="alert warning" style={{ marginBottom: "20px" }}>
        <ShieldAlert size={16} /> Sandbox Notice: Payment checkout uses test mode only. See our{" "}
        <Link to="/terms">Terms</Link> and <Link to="/refund-policy">Refund Policy</Link>.
      </div>

      {error && <div className="alert error" style={{ marginBottom: "16px" }}>{error}</div>}
      {success && <div className="alert success" style={{ marginBottom: "16px" }}>{success}</div>}

      <div className="cards-grid">
        {plans.map((plan) => {
          const isCurrent = user && currentPlan === plan.code;
          const price =
            currency === "INR"
              ? `₹${plan.price_inr_monthly.toLocaleString()}`
              : `$${plan.price_usd_monthly}`;

          return (
            <article
              key={plan.code}
              className={`card pricing-card ${plan.code === "pro" ? "highlighted" : ""}`}
            >
              <div>
                <div className="card-head">
                  <h3>{plan.name}</h3>
                  {isCurrent && <span className="plan-pill">CURRENT</span>}
                </div>
                <p className="muted small-text">{plan.tagline}</p>
                <div className="price-tag">
                  {price}
                  <span>/month</span>
                </div>

                <ul className="check-list">
                  {plan.features.map((feat) => (
                    <li key={feat}>
                      <CheckCircle2 size={16} /> {feat}
                    </li>
                  ))}
                </ul>
              </div>

              <button
                type="button"
                className={`btn full ${plan.code === "pro" ? "primary" : ""}`}
                disabled={isCurrent || loadingPlan === plan.code}
                onClick={() => startCheckout(plan.code)}
              >
                {isCurrent
                  ? "Current plan"
                  : loadingPlan === plan.code
                  ? "Starting checkout..."
                  : plan.code === "free"
                  ? "Manage in Billing"
                  : `Upgrade to ${plan.name} (Test)`}
              </button>
            </article>
          );
        })}
      </div>

      {sandboxOrder && (
        <div className="modal-backdrop">
          <div className="card modal-card">
            <div className="eyebrow">Razorpay Sandbox Checkout</div>
            <h2>Test Payment — {sandboxOrder.plan_name}</h2>
            <p className="muted">
              Simulating Razorpay Test Checkout for order{" "}
              <code>{sandboxOrder.order_id}</code> (₹
              {(sandboxOrder.amount_paise / 100).toLocaleString()} INR).
            </p>
            <div className="actions end" style={{ marginTop: "20px" }}>
              <button
                type="button"
                className="btn"
                onClick={() => setSandboxOrder(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn primary"
                onClick={confirmSandboxPayment}
                disabled={Boolean(loadingPlan)}
              >
                Simulate successful payment
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
