export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export const WS_BASE_URL = (
  import.meta.env.VITE_WS_URL ||
  API_BASE_URL.replace(/^http/, "ws") + "/ws"
).replace(/\/+$/, "");

export const RAZORPAY_KEY_ID = import.meta.env.VITE_RAZORPAY_KEY_ID || "";

export const GOOGLE_WEB_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_WEB_CLIENT_ID || "";

export const LANGUAGES = [
  { code: "en", speech: "en-IN", label: "English", native: "English" },
  { code: "hi", speech: "hi-IN", label: "Hindi", native: "हिन्दी" },
  { code: "mr", speech: "mr-IN", label: "Marathi", native: "मराठी" },
  { code: "bn", speech: "bn-IN", label: "Bengali", native: "বাংলা" },
  { code: "gu", speech: "gu-IN", label: "Gujarati", native: "ગુજરાતી" },
  { code: "ta", speech: "ta-IN", label: "Tamil", native: "தமிழ்" },
  { code: "te", speech: "te-IN", label: "Telugu", native: "తెలుగు" },
  { code: "kn", speech: "kn-IN", label: "Kannada", native: "ಕನ್ನಡ" },
];

export const QUICK_REACTIONS = ["👍", "❤️", "😂", "👏", "🎉", "🔥", "😊", "🤔"];

export function getLanguage(code) {
  return LANGUAGES.find((lang) => lang.code === code) || LANGUAGES[0];
}
