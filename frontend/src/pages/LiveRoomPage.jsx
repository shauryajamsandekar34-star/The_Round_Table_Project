import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import {
  Check,
  Copy,
  Download,
  Lock,
  Mic,
  MicOff,
  PhoneOff,
  Send,
  ShieldAlert,
  Unlock,
  UserX,
} from "lucide-react";
import { LANGUAGES, QUICK_REACTIONS, WS_BASE_URL, getLanguage } from "../config";
import { useAuth } from "../context/AuthContext";
import { apiRequest, getAuthToken } from "../lib/api";

function getSpeechRecognition() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

const FONT_SIZE_MAP = {
  sm: "15px",
  md: "17px",
  lg: "20px",
  xl: "24px",
};

const FONT_SIZE_LABELS = {
  sm: "Small text (15px)",
  md: "Medium text (17px)",
  lg: "Large text (20px)",
  xl: "Extra large text (24px)",
};

function formatRemaining(seconds) {
  if (seconds == null) return "";
  const hrs = Math.floor(seconds / 3600);
  const mins = Math.floor((seconds % 3600) / 60);
  const secs = seconds % 60;
  const pad = (n) => String(n).padStart(2, "0");
  return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

export default function LiveRoomPage() {
  const { code } = useParams();
  const roomCode = (code || "").trim().toUpperCase();
  const location = useLocation();
  const navigate = useNavigate();
  const { user, profile } = useAuth();

  const initialState = location.state || {};
  const [displayName] = useState(
    initialState.displayName || profile?.display_name || user?.displayName || "Participant"
  );
  const [speakLanguage, setSpeakLanguage] = useState(
    initialState.speakLang || profile?.preferred_speak_lang || "en"
  );
  const [captionLanguage, setCaptionLanguage] = useState(
    initialState.captionLang || profile?.preferred_caption_lang || "hi"
  );

  const [roomMeta, setRoomMeta] = useState(null);
  const [participants, setParticipants] = useState([]);
  const [captions, setCaptions] = useState([]);
  const [interimText, setInterimText] = useState("");
  const [typedCaption, setTypedCaption] = useState("");
  const [reactions, setReactions] = useState([]);
  const [connection, setConnection] = useState("Connecting");
  const [micOn, setMicOn] = useState(false);
  const [error, setError] = useState("");
  const [copiedInvite, setCopiedInvite] = useState(false);
  const [showEmojiPicker, setShowEmojiPicker] = useState(false);
  const [fontSize, setFontSize] = useState("md");
  const [isOwner, setIsOwner] = useState(false);
  const [remainingSeconds, setRemainingSeconds] = useState(null);

  const socketRef = useRef(null);
  const streamRef = useRef(null);
  const recognitionRef = useRef(null);
  const recorderTimerRef = useRef(null);
  const recorderRef = useRef(null);
  const recognitionActiveRef = useRef(false);
  const restartTimerRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const heartbeatTimerRef = useRef(null);
  const intentionalLeaveRef = useRef(false);
  const retryCountRef = useRef(0);
  const clientIdRef = useRef(crypto.randomUUID());
  const speakLangRef = useRef(speakLanguage);
  const captionLangRef = useRef(captionLanguage);
  const captionEndRef = useRef(null);

  useEffect(() => {
    speakLangRef.current = speakLanguage;
  }, [speakLanguage]);

  useEffect(() => {
    captionLangRef.current = captionLanguage;
  }, [captionLanguage]);

  const speechSupported = Boolean(getSpeechRecognition());
  const mediaRecorderSupported = typeof window.MediaRecorder !== "undefined";

  const stopSpeechRecognition = useCallback(() => {
    recognitionActiveRef.current = false;
    setInterimText("");
    if (restartTimerRef.current) {
      clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
    if (recorderTimerRef.current) {
      clearInterval(recorderTimerRef.current);
      recorderTimerRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try {
        recorderRef.current.stop();
      } catch {
        // Already stopped
      }
      recorderRef.current = null;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // Already stopped
      }
      recognitionRef.current = null;
    }
  }, []);

  const stopMediaStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
  }, []);

  const sendWs = useCallback((payload) => {
    const ws = socketRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }, []);

  const connectSocket = useCallback(async () => {
    if (intentionalLeaveRef.current) return;

    setConnection(retryCountRef.current > 0 ? "Reconnecting..." : "Connecting");

    try {
      const meta = await apiRequest(`/api/rooms/${encodeURIComponent(roomCode)}`);
      setRoomMeta(meta);
      setIsOwner(meta.is_owner);
      if (typeof meta.remaining_seconds === "number") {
        setRemainingSeconds(meta.remaining_seconds);
      }
      if (!meta.is_active) {
        setError("This room session has ended.");
        setConnection("Disconnected");
        return;
      }
    } catch (err) {
      setError(err.message || "Room not found.");
      setConnection("Disconnected");
      return;
    }

    const token = await getAuthToken();
    if (!token) {
      setError("Authentication session expired. Please log in again.");
      setConnection("Disconnected");
      return;
    }

    const url =
      `${WS_BASE_URL}/${encodeURIComponent(roomCode)}` +
      `?token=${encodeURIComponent(token)}` +
      `&name=${encodeURIComponent(displayName)}` +
      `&client_id=${encodeURIComponent(clientIdRef.current)}` +
      `&language=${encodeURIComponent(speakLangRef.current)}` +
      `&caption_language=${encodeURIComponent(captionLangRef.current)}`;

    const ws = new WebSocket(url);
    socketRef.current = ws;

    ws.onopen = () => {
      retryCountRef.current = 0;
      setError("");
      setConnection(recognitionActiveRef.current ? "Listening" : "Connected");

      if (heartbeatTimerRef.current) clearInterval(heartbeatTimerRef.current);
      heartbeatTimerRef.current = setInterval(() => {
        sendWs({ type: "ping" });
      }, 25000);
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "connected") {
          setIsOwner(msg.role === "host");
          return;
        }
        if (msg.type === "participants") {
          setParticipants(msg.participants || []);
          return;
        }
        if (msg.type === "caption") {
          setCaptions((prev) => [...prev.slice(-99), msg]);
          return;
        }
        if (msg.type === "room_state") {
          setRoomMeta((prev) =>
            prev
              ? {
                  ...prev,
                  is_locked: msg.is_locked,
                  is_active: msg.is_active,
                  save_transcripts: msg.save_transcripts,
                }
              : prev
          );
          return;
        }
        if (msg.type === "room_ended" || msg.type === "kicked") {
          intentionalLeaveRef.current = true;
          setError(msg.reason || msg.message || "Disconnected from room.");
          setConnection("Disconnected");
          stopSpeechRecognition();
          stopMediaStream();
          setMicOn(false);
          return;
        }
        if (msg.type === "reaction") {
          const item = { ...msg, id: `${Date.now()}-${Math.random()}` };
          setReactions((prev) => [...prev.slice(-24), item]);
          setTimeout(() => {
            setReactions((prev) => prev.filter((r) => r.id !== item.id));
          }, 3000);
          return;
        }
        if (msg.type === "error") {
          setError(msg.message || "Room message error.");
        }
      } catch {
        // Ignore malformed frame
      }
    };

    ws.onclose = (event) => {
      if (heartbeatTimerRef.current) {
        clearInterval(heartbeatTimerRef.current);
        heartbeatTimerRef.current = null;
      }

      if (intentionalLeaveRef.current) {
        setConnection("Disconnected");
        return;
      }

      if ([4001, 4003, 4004, 4008, 4009].includes(event.code)) {
        setConnection("Disconnected");
        setError(event.reason || "Connection rejected by server.");
        return;
      }

      if (retryCountRef.current < 5) {
        const delayMs = Math.min(8000, 1000 * 2 ** retryCountRef.current);
        retryCountRef.current += 1;
        setConnection("Reconnecting...");
        reconnectTimerRef.current = setTimeout(connectSocket, delayMs);
      } else {
        setConnection("Disconnected");
        setError("Lost connection to room. Refresh or rejoin to reconnect.");
      }
    };

    ws.onerror = () => {
      setConnection("Connection error");
    };
  }, [
    displayName,
    roomCode,
    sendWs,
    stopMediaStream,
    stopSpeechRecognition,
  ]);

  useEffect(() => {
    intentionalLeaveRef.current = false;
    connectSocket();

    return () => {
      intentionalLeaveRef.current = true;
      if (reconnectTimerRef.current) clearTimeout(reconnectTimerRef.current);
      if (heartbeatTimerRef.current) clearInterval(heartbeatTimerRef.current);
      stopSpeechRecognition();
      stopMediaStream();
      if (socketRef.current) {
        socketRef.current.close();
        socketRef.current = null;
      }
    };
  }, [connectSocket, stopMediaStream, stopSpeechRecognition]);

  useEffect(() => {
    captionEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [captions.length]);

  useEffect(() => {
    if (remainingSeconds == null || remainingSeconds <= 0) return;
    const timer = setInterval(() => {
      setRemainingSeconds((prev) => (prev != null && prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [remainingSeconds != null && remainingSeconds > 0]);

  const startSpeechRecognition = useCallback(
    (langCode) => {
      const SpeechAPI = getSpeechRecognition();
      if (!SpeechAPI) {
        setError(
          "Live browser speech recognition requires Chrome or Edge. You can still type captions below or read live translations."
        );
        return;
      }

      stopSpeechRecognition();

      const recognition = new SpeechAPI();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = getLanguage(langCode).speech;

      recognition.onstart = () => setConnection("Listening");

      recognition.onresult = (event) => {
        let interim = "";
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          if (result.isFinal) {
            const finalText = result[0]?.transcript?.trim();
            if (finalText) {
              const ok = sendWs({
                type: "caption",
                text: finalText,
                source_language: langCode,
                caption_id: crypto.randomUUID(),
                timestamp: new Date().toISOString(),
              });
              if (!ok) setError("Could not send caption. Reconnecting...");
            }
            setInterimText("");
          } else {
            interim += result[0]?.transcript || "";
          }
        }
        if (interim.trim()) setInterimText(interim.trim());
      };

      recognition.onerror = (event) => {
        if (["not-allowed", "service-not-allowed"].includes(event.error)) {
          recognitionActiveRef.current = false;
          setMicOn(false);
          setError("Microphone or speech permission was denied.");
          setConnection("Connected");
        } else if (event.error === "audio-capture") {
          setError("No microphone was detected.");
        }
      };

      recognition.onend = () => {
        if (!recognitionActiveRef.current || intentionalLeaveRef.current) return;
        restartTimerRef.current = setTimeout(() => {
          if (!recognitionActiveRef.current || intentionalLeaveRef.current) return;
          try {
            recognition.start();
          } catch {
            startSpeechRecognition(langCode);
          }
        }, 350);
      };

      recognitionRef.current = recognition;
      recognitionActiveRef.current = true;
      try {
        recognition.start();
      } catch {
        // Ignore start race
      }
    },
    [sendWs, stopSpeechRecognition]
  );

  const startServerAudioCapture = useCallback(
    (stream, langCode) => {
      if (!mediaRecorderSupported) {
        setError(
          "Audio recording is unavailable in this WebView. Use the text box below to send captions."
        );
        return;
      }

      stopSpeechRecognition();
      recognitionActiveRef.current = true;
      setConnection("Listening (Cloud STT)");

      const startChunk = () => {
        if (!recognitionActiveRef.current || intentionalLeaveRef.current) return;
        const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
          ? "audio/webm;codecs=opus"
          : "audio/webm";
        const recorder = new MediaRecorder(stream, { mimeType });
        const chunks = [];
        recorder.ondataavailable = (ev) => {
          if (ev.data && ev.data.size > 0) chunks.push(ev.data);
        };
        recorder.onstop = async () => {
          if (!chunks.length) return;
          const blob = new Blob(chunks, { type: mimeType });
          if (blob.size < 1200) return;
          const buffer = await blob.arrayBuffer();
          const bytes = new Uint8Array(buffer);
          let binary = "";
          for (let i = 0; i < bytes.length; i += 1) {
            binary += String.fromCharCode(bytes[i]);
          }
          const audioBase64 = btoa(binary);
          try {
            const res = await apiRequest("/api/speech/transcribe", {
              method: "POST",
              body: JSON.stringify({
                audio_base64: audioBase64,
                mime_type: mimeType,
                language: langCode,
              }),
            });
            if (res?.text) {
              sendWs({
                type: "caption",
                text: res.text,
                source_language: langCode,
                caption_id: crypto.randomUUID(),
                timestamp: new Date().toISOString(),
              });
            }
          } catch (err) {
            setError(err.message);
          }
        };
        recorderRef.current = recorder;
        recorder.start();
        setTimeout(() => {
          if (recorder.state === "recording") recorder.stop();
        }, 4000);
      };

      startChunk();
      recorderTimerRef.current = setInterval(startChunk, 4200);
    },
    [mediaRecorderSupported, sendWs, stopSpeechRecognition]
  );

  const toggleMic = async () => {
    if (micOn) {
      stopSpeechRecognition();
      stopMediaStream();
      setMicOn(false);
      setConnection(
        socketRef.current?.readyState === WebSocket.OPEN ? "Connected" : "Disconnected"
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
        video: false,
      });
      streamRef.current = stream;
      setMicOn(true);
      setError("");
      if (speechSupported) {
        startSpeechRecognition(speakLanguage);
      } else {
        startServerAudioCapture(stream, speakLanguage);
      }
    } catch (err) {
      setError(
        err?.name === "NotAllowedError"
          ? "Microphone permission denied."
          : "Could not access microphone."
      );
    }
  };

  const handleSpeakLangChange = (e) => {
    const next = e.target.value;
    setSpeakLanguage(next);
    sendWs({ type: "settings", language: next });
    if (micOn) {
      if (speechSupported) {
        startSpeechRecognition(next);
      } else if (streamRef.current) {
        startServerAudioCapture(streamRef.current, next);
      }
    }
  };

  const handleCaptionLangChange = (e) => {
    const next = e.target.value;
    setCaptionLanguage(next);
    sendWs({ type: "settings", caption_language: next });
  };

  const handleSendTyped = (e) => {
    e.preventDefault();
    const text = typedCaption.trim();
    if (!text) return;
    if (
      sendWs({
        type: "caption",
        text,
        source_language: speakLanguage,
        caption_id: crypto.randomUUID(),
        timestamp: new Date().toISOString(),
      })
    ) {
      setTypedCaption("");
    }
  };

  const copyInvite = async () => {
    const link = `${window.location.origin}/join/${roomCode}`;
    await navigator.clipboard.writeText(link).catch(() => {});
    setCopiedInvite(true);
    setTimeout(() => setCopiedInvite(false), 2000);
  };

  const toggleLockRoom = async () => {
    if (!roomMeta) return;
    try {
      const updated = await apiRequest(`/api/rooms/${encodeURIComponent(roomCode)}`, {
        method: "PATCH",
        body: JSON.stringify({ is_locked: !roomMeta.is_locked }),
      });
      setRoomMeta((prev) => ({ ...prev, is_locked: updated.is_locked }));
    } catch (err) {
      setError(err.message);
    }
  };

  const endRoomSession = async () => {
    try {
      await apiRequest(`/api/rooms/${encodeURIComponent(roomCode)}`, {
        method: "PATCH",
        body: JSON.stringify({ is_active: false }),
      });
      leaveRoom();
    } catch (err) {
      setError(err.message);
    }
  };

  const kickParticipant = async (clientId) => {
    try {
      await apiRequest(`/api/rooms/${encodeURIComponent(roomCode)}/kick`, {
        method: "POST",
        body: JSON.stringify({ client_id: clientId }),
      });
    } catch (err) {
      setError(err.message);
    }
  };

  const exportTranscript = async (format) => {
    try {
      const res = await apiRequest(
        `/api/rooms/${encodeURIComponent(roomCode)}/transcripts?format=${format}`,
        { rawResponse: true }
      );
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${roomCode}-transcript.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message);
    }
  };

  const leaveRoom = () => {
    intentionalLeaveRef.current = true;
    stopSpeechRecognition();
    stopMediaStream();
    if (socketRef.current) {
      socketRef.current.close();
      socketRef.current = null;
    }
    navigate("/dashboard");
  };

  return (
    <main className="room-page">
      <div className="room-header">
        <div>
          <div className="room-title-row">
            <h1>{roomMeta?.title || "Roundtable Room"}</h1>
            <span className="code-chip">{roomCode}</span>
            {roomMeta?.is_locked && (
              <span className="status-badge warn">
                <Lock size={12} /> Locked
              </span>
            )}
          </div>
          <div className="connection">
            <span
              className={`dot ${
                connection === "Listening" || connection === "Connected"
                  ? "ok"
                  : connection.includes("Reconnect") || connection === "Connecting"
                  ? "warn"
                  : "err"
              }`}
            />
            <span>{connection}</span>
            <span className="muted">· Reading in {getLanguage(captionLanguage).label}</span>
            {remainingSeconds != null && (
              <span
                className={`timer-chip ${remainingSeconds <= 300 ? "warn" : ""}`}
                title="Remaining session time for host's plan"
              >
                Time left: {formatRemaining(remainingSeconds)}
              </span>
            )}
          </div>
        </div>

        <div className="actions">
          <button type="button" className="btn small" onClick={copyInvite}>
            {copiedInvite ? <Check size={15} /> : <Copy size={15} />}
            {copiedInvite ? "Copied link" : "Copy invite"}
          </button>

          {roomMeta?.save_transcripts && (
            <button
              type="button"
              className="btn small"
              onClick={() => exportTranscript("md")}
              title="Download Markdown transcript"
            >
              <Download size={15} /> Export
            </button>
          )}

          {isOwner && (
            <>
              <button type="button" className="btn small" onClick={toggleLockRoom}>
                {roomMeta?.is_locked ? <Unlock size={15} /> : <Lock size={15} />}
                {roomMeta?.is_locked ? "Unlock" : "Lock"}
              </button>
              <button type="button" className="btn small danger" onClick={endRoomSession}>
                End room
              </button>
            </>
          )}

          <button type="button" className="btn small" onClick={leaveRoom}>
            <PhoneOff size={15} /> Leave
          </button>
        </div>
      </div>

      {!speechSupported && (
        <div className="alert warning" style={{ marginBottom: "16px" }}>
          <ShieldAlert size={16} /> Native browser SpeechRecognition is unavailable in this browser/WebView. Microphone audio will use Cloud STT fallback if enabled on the server, or you can type captions below.
        </div>
      )}

      {error && (
        <div className="alert error" style={{ marginBottom: "16px" }}>
          {error}
        </div>
      )}

      <div className="room-grid">
        <section className="panel captions">
          <div className="panel-head">
            <strong>Live captions</strong>
            <div className="font-size-picker" aria-label="Caption text size">
              <span className="muted small-text" style={{ marginRight: "6px" }}>
                Text size
              </span>
              {["sm", "md", "lg", "xl"].map((sz) => (
                <button
                  key={sz}
                  type="button"
                  title={FONT_SIZE_LABELS[sz]}
                  className={`size-chip ${fontSize === sz ? "active" : ""}`}
                  onClick={() => setFontSize(sz)}
                >
                  {sz.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          <div className="caption-list">
            {captions.length === 0 ? (
              <div className="empty">
                <strong>No live speech yet</strong>
                <span>
                  Turn on your microphone or type a message below to broadcast live translated captions.
                </span>
              </div>
            ) : (
              captions.map((caption, index) => (
                <div
                  className="caption-row"
                  key={`${caption.caption_id || caption.timestamp}-${index}`}
                >
                  <div className="caption-meta">
                    <div className="speaker">{caption.speaker}</div>
                    <div className="caption-language">
                      Spoke {getLanguage(caption.source_language || "en").label}
                    </div>
                  </div>

                  <div>
                    <div
                      className="caption-body"
                      style={{ fontSize: FONT_SIZE_MAP[fontSize] }}
                    >
                      {caption.text}
                    </div>

                    <div className="caption-tags">
                      {caption.translated ? (
                        <span className="badge translated">
                          Translated to {getLanguage(caption.target_language).label}
                        </span>
                      ) : caption.translation_error ? (
                        <span className="badge error">
                          Translation unavailable ({caption.translation_error})
                        </span>
                      ) : (
                        <span className="badge original">Original</span>
                      )}
                    </div>

                    {caption.translated &&
                      caption.original_text &&
                      caption.original_text !== caption.text && (
                        <details className="original-caption">
                          <summary>Show original ({getLanguage(caption.source_language).label})</summary>
                          <div>{caption.original_text}</div>
                        </details>
                      )}
                  </div>
                </div>
              ))
            )}
            {interimText && (
              <div className="interim-pill">
                <span className="dot ok" /> Speaking: {interimText}
              </div>
            )}
            <div ref={captionEndRef} />
          </div>

          {reactions.length > 0 && (
            <div className="reaction-overlay">
              {reactions.map((r) => (
                <div className="floating-reaction" key={r.id}>
                  <span>{r.reaction}</span>
                  <small>{r.name}</small>
                </div>
              ))}
            </div>
          )}

          <div className="room-composer">
            <div className="reaction-picker-wrap">
              <button
                type="button"
                className="btn small"
                onClick={() => setShowEmojiPicker((o) => !o)}
              >
                😊 React
              </button>
              {showEmojiPicker && (
                <div className="emoji-picker">
                  {QUICK_REACTIONS.map((emoji) => (
                    <button
                      key={emoji}
                      type="button"
                      className="emoji-button"
                      onClick={() => {
                        sendWs({ type: "reaction", reaction: emoji });
                        setShowEmojiPicker(false);
                      }}
                    >
                      {emoji}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <form onSubmit={handleSendTyped} className="typed-caption-form">
              <input
                value={typedCaption}
                onChange={(e) => setTypedCaption(e.target.value)}
                placeholder={`Type a message in ${getLanguage(speakLanguage).label}...`}
                maxLength={500}
              />
              <button type="submit" className="btn primary small" aria-label="Send caption">
                <Send size={15} />
              </button>
            </form>
          </div>
        </section>

        <aside className="panel sidebar">
          <div className="side-section">
            <div className="side-title">
              Microphone
            </div>
            <button
              type="button"
              className={`btn full ${micOn ? "success-btn" : "primary"}`}
              onClick={toggleMic}
            >
              {micOn ? <Mic size={16} /> : <MicOff size={16} />}
              {micOn ? "Microphone ON (Stop)" : "Turn ON Microphone"}
            </button>
          </div>

          <div className="side-section">
            <div className="side-title">Your languages</div>
            <label className="field">
              <span>I speak</span>
              <select value={speakLanguage} onChange={handleSpeakLangChange}>
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.native})
                  </option>
                ))}
              </select>
            </label>

            <label className="field" style={{ marginBottom: 0 }}>
              <span>Show captions in</span>
              <select value={captionLanguage} onChange={handleCaptionLangChange}>
                {LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.label} ({l.native})
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="side-section">
            <div className="side-title">
              Participants ({participants.length}
              {roomMeta?.max_participants ? ` / ${roomMeta.max_participants}` : ""})
            </div>

            <div className="participants-list">
              {participants.map((person) => (
                <div className="participant" key={person.client_id}>
                  <span className="avatar">
                    {person.name.slice(0, 2).toUpperCase()}
                  </span>
                  <div>
                    <strong>
                      {person.name} {person.role === "host" ? "(Host)" : ""}
                    </strong>
                    <small className="muted">
                      Reads {getLanguage(person.caption_language || "en").label}
                    </small>
                  </div>
                  {isOwner && person.client_id !== clientIdRef.current ? (
                    <button
                      type="button"
                      className="icon-btn danger"
                      title="Remove participant"
                      onClick={() => kickParticipant(person.client_id)}
                    >
                      <UserX size={14} />
                    </button>
                  ) : (
                    <span className="dot ok" />
                  )}
                </div>
              ))}
            </div>
          </div>
        </aside>
      </div>
    </main>
  );
}
