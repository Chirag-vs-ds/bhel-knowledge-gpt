import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  createConversation,
  documentFileUrl,
  fetchAnalytics,
  fetchHealth,
  fetchInsights,
  listDocuments,
  streamChat,
  uploadDocument,
} from "../api";
import { useSpeech } from "../hooks/useSpeech";
import { useVoice } from "../hooks/useVoice";
import type {
  AnalyticsDashboard,
  ChatMessage,
  DocumentCategory,
  DocumentInfo,
  DocumentInsights,
  HealthResponse,
  LanguagePreference,
} from "../types";
import { AnalyticsPanel } from "./AnalyticsPanel";
import { UploadPanel } from "./UploadPanel";

const CATEGORIES: { value: DocumentCategory; label: string }[] = [
  { value: "sop", label: "SOP" },
  { value: "manual", label: "Manual" },
  { value: "policy", label: "Policy" },
  { value: "report", label: "Report" },
  { value: "maintenance", label: "Maintenance Guide" },
  { value: "training", label: "Training" },
  { value: "other", label: "Other" },
];

type View = "chat" | "upload" | "analytics";

export function ChatApp() {
  const [view, setView] = useState<View>("chat");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [insights, setInsights] = useState<DocumentInsights[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsDashboard | null>(null);
  const [selectedDocIds, setSelectedDocIds] = useState<Set<string>>(new Set());
  const [filterCategory, setFilterCategory] = useState<DocumentCategory | "">("");
  const [language, setLanguage] = useState<LanguagePreference>("auto");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<string | undefined>();
  const [loading, setLoading] = useState(false);
  const [useStream, setUseStream] = useState(true);
  const chatEndRef = useRef<HTMLDivElement>(null);

  const voice = useVoice();
  const speech = useSpeech();
  const displayName = localStorage.getItem("bhel_user") || "BHEL Staff";

  const refresh = useCallback(async () => {
    try {
      const [h, docs, ins] = await Promise.all([
        fetchHealth(),
        listDocuments(),
        fetchInsights(),
      ]);
      setHealth(h);
      setDocuments(docs);
      setInsights(ins);
    } catch {
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (view === "analytics") {
      fetchAnalytics().then(setAnalytics).catch(() => setAnalytics(null));
    }
  }, [view]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, voice.interim]);

  const allSuggestions = insights.flatMap((i) => i.suggested_questions).slice(0, 8);

  const handleSend = async (text?: string, inputMode: "text" | "voice" = "text") => {
    const msg = (text ?? input).trim();
    if (!msg || loading) return;
    setInput("");

    const userMsg: ChatMessage = {
      id: crypto.randomUUID(),
      role: "user",
      content: msg,
    };
    setMessages((m) => [...m, userMsg]);
    setLoading(true);

    const assistantId = crypto.randomUUID();
    setMessages((m) => [
      ...m,
      { id: assistantId, role: "assistant", content: "", streaming: true },
    ]);

    try {
      let fullAnswer = "";
      let meta: Record<string, unknown> = {};

      if (useStream) {
        await streamChat(msg, {
          conversationId,
          documentIds: selectedDocIds.size ? Array.from(selectedDocIds) : undefined,
          category: filterCategory || undefined,
          language,
          inputMode,
          onMeta: (m) => {
            meta = m;
            if (m.conversation_id) setConversationId(String(m.conversation_id));
          },
          onToken: (t) => {
            fullAnswer += t;
            setMessages((m) =>
              m.map((x) =>
                x.id === assistantId ? { ...x, content: fullAnswer } : x
              )
            );
          },
          onDone: () => {},
        });
      } else {
        const { sendChat } = await import("../api");
        const res = await sendChat(msg, {
          conversationId,
          documentIds: selectedDocIds.size ? Array.from(selectedDocIds) : undefined,
          category: filterCategory || undefined,
          language,
          inputMode,
        });
        fullAnswer = res.answer;
        meta = res as unknown as Record<string, unknown>;
        setConversationId(res.conversation_id);
      }

      const citations = (meta.citations as ChatMessage["citations"]) ?? [];
      const responseLang = String(meta.response_language ?? "english");

      setMessages((m) =>
        m.map((x) =>
          x.id === assistantId
            ? {
                ...x,
                content: fullAnswer,
                citations,
                streaming: false,
                detected_language: String(meta.detected_language),
                response_language: responseLang,
              }
            : x
        )
      );

      if (!speech.muted && fullAnswer) {
        speech.speak(fullAnswer, responseLang === "hinglish" ? "hi" : "en");
        voice.setStatus("speaking");
        setTimeout(() => voice.setStatus("idle"), 2000);
      }
    } catch (e) {
      setMessages((m) =>
        m.map((x) =>
          x.id === assistantId
            ? {
                ...x,
                content:
                  e instanceof Error
                    ? e.message
                    : "Unable to reach knowledge service.",
                streaming: false,
              }
            : x
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const onVoiceDone = async (transcript: string) => {
    await handleSend(transcript, "voice");
  };

  const newChat = async () => {
    const conv = await createConversation();
    setConversationId(conv.id);
    setMessages([]);
  };

  const downloadChat = () => {
    const text = messages
      .map((m) => `${m.role.toUpperCase()}: ${m.content}`)
      .join("\n\n");
    const blob = new Blob([text], { type: "text/plain" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `bhel-chat-${Date.now()}.txt`;
    a.click();
  };

  const copyText = (text: string) => navigator.clipboard.writeText(text);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo">BHEL</div>
          <div>
            <h1>KnowledgeGPT</h1>
            <p>Voice · Hinglish · RAG</p>
          </div>
        </div>

        {health && (
          <div className="status-pill">
            <span className={`status-dot ${health.llm_available ? "" : "off"}`} />
            {health.documents_indexed} docs · {health.chunks_indexed} chunks ·{" "}
            {health.llm_available ? "LLM ready" : "Retrieval"}
          </div>
        )}

        <div className="lang-toggle">
          <span>Language</span>
          {(["auto", "english", "hinglish"] as LanguagePreference[]).map((l) => (
            <button
              key={l}
              className={language === l ? "active" : ""}
              onClick={() => setLanguage(l)}
            >
              {l === "auto" ? "Auto" : l === "english" ? "English" : "Hinglish"}
            </button>
          ))}
        </div>

        <button className={`nav-btn ${view === "chat" ? "active" : ""}`} onClick={() => setView("chat")}>
          Ask questions
        </button>
        <button className={`nav-btn ${view === "upload" ? "active" : ""}`} onClick={() => setView("upload")}>
          Upload documents
        </button>
        <button className={`nav-btn ${view === "analytics" ? "active" : ""}`} onClick={() => setView("analytics")}>
          Analytics
        </button>
        <button className="nav-btn" onClick={newChat}>
          + New chat
        </button>

        {insights.length > 0 && view === "chat" && (
          <div className="insights-box">
            <h4>Training topics</h4>
            {insights[0].key_topics.slice(0, 4).map((t) => (
              <span key={t} className="topic-chip">
                {t}
              </span>
            ))}
          </div>
        )}

        <div className="doc-list">
          {documents.map((doc) => (
            <div
              key={doc.id}
              className={`doc-item ${selectedDocIds.has(doc.id) ? "selected" : ""}`}
              onClick={() =>
                setSelectedDocIds((prev) => {
                  const n = new Set(prev);
                  if (n.has(doc.id)) n.delete(doc.id);
                  else n.add(doc.id);
                  return n;
                })
              }
            >
              <div className="title">{doc.title}</div>
              <div className="meta">
                {doc.category} · {doc.chunk_count} chunks
              </div>
            </div>
          ))}
        </div>
      </aside>

      <main className="main">
        <header className="header">
          <h2>
            {view === "chat" && "Voice-enabled document Q&A"}
            {view === "upload" && "Upload knowledge"}
            {view === "analytics" && "Usage analytics"}
          </h2>
          <span className="user-badge">{displayName}</span>
        </header>

        {view === "upload" ? (
          <UploadPanel
            categories={CATEGORIES}
            onUploaded={() => {
              refresh();
              setView("chat");
            }}
          />
        ) : view === "analytics" ? (
          <AnalyticsPanel data={analytics} documents={documents} />
        ) : (
          <>
            <div className="chat-area">
              {messages.length === 0 && (
                <div className="welcome">
                  <h3>BHEL KnowledgeGPT — Text & Voice</h3>
                  <p>
                    Ask in English or Hinglish. Use the mic for voice queries. Answers
                    come only from uploaded documents with citations.
                  </p>
                  <div className="suggestions">
                    {(allSuggestions.length
                      ? allSuggestions
                      : [
                          "Turbine ka vibration level kitna hona chahiye?",
                          "What is the acceptable vibration level?",
                          "Emergency shutdown procedure explain karo.",
                        ]
                    ).map((s) => (
                      <button key={s} className="suggestion" onClick={() => handleSend(s)}>
                        {s}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((msg) => (
                <div key={msg.id} className={`message ${msg.role}`}>
                  <div className="bubble">
                    {msg.role === "assistant" ? (
                      <>
                        {msg.streaming && !msg.content && (
                          <span className="typing">Thinking…</span>
                        )}
                        <ReactMarkdown>{msg.content}</ReactMarkdown>
                      </>
                    ) : (
                      <p>{msg.content}</p>
                    )}
                    {msg.role === "assistant" && msg.content && (
                      <div className="msg-actions">
                        <button type="button" onClick={() => copyText(msg.content)}>
                          Copy
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            speech.replay(
                              msg.content,
                              msg.response_language === "hinglish" ? "hi" : "en"
                            )
                          }
                        >
                          Replay voice
                        </button>
                      </div>
                    )}
                    {msg.citations && msg.citations.length > 0 && (
                      <div className="citations">
                        <h4>Sources</h4>
                        {msg.citations.map((c, i) => (
                          <a
                            key={i}
                            className="citation-card citation-link"
                            href={documentFileUrl(c.document_id)}
                            target="_blank"
                            rel="noreferrer"
                          >
                            <strong>{c.document_title}</strong>
                            <br />
                            {c.filename}
                            {c.page != null && ` · Page ${c.page}`}
                            {" · "}
                            Relevance {(c.relevance_score * 100).toFixed(0)}%
                            <div className="excerpt">{c.excerpt}</div>
                          </a>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {voice.status === "listening" && (
                <div className="voice-status listening">
                  <div className="mic-pulse" />
                  <p>Listening… {voice.timer}s</p>
                  {voice.interim && <p className="interim">{voice.interim}</p>}
                </div>
              )}
              {voice.status === "processing" && (
                <div className="voice-status">Processing speech…</div>
              )}
              {speech.speaking && (
                <div className="voice-status speaking">
                  <div className="voice-waves">
                    <span /><span /><span /><span />
                  </div>
                  <p>Speaking answer…</p>
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="input-bar">
              <div className="voice-toolbar">
                {voice.status === "listening" ? (
                  <>
                    <button className="btn btn-primary mic-btn recording" onClick={voice.stopRecording}>
                      Stop
                    </button>
                    <button className="btn btn-ghost" onClick={voice.cancelRecording}>
                      Cancel
                    </button>
                  </>
                ) : (
                  <button
                    className="btn btn-primary mic-btn"
                    disabled={loading}
                    onClick={() => voice.startRecording(onVoiceDone)}
                    title="Voice input"
                  >
                    🎤 Mic
                  </button>
                )}
                <button
                  className="btn btn-ghost"
                  onClick={() => speech.setMuted(!speech.muted)}
                  title={speech.muted ? "Unmute TTS" : "Mute TTS"}
                >
                  {speech.muted ? "🔇" : "🔊"}
                </button>
                {speech.speaking && (
                  <button className="btn btn-ghost" onClick={speech.stop}>
                    Stop voice
                  </button>
                )}
                <label className="stream-toggle">
                  <input
                    type="checkbox"
                    checked={useStream}
                    onChange={(e) => setUseStream(e.target.checked)}
                  />
                  Stream
                </label>
                <button className="btn btn-ghost" onClick={downloadChat} disabled={!messages.length}>
                  Download chat
                </button>
              </div>
              <form
                className="input-wrap"
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSend();
                }}
              >
                <textarea
                  rows={1}
                  placeholder="English or Hinglish… e.g. Turbine ka vibration level kitna hona chahiye?"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      handleSend();
                    }
                  }}
                />
                <button type="submit" className="btn btn-primary" disabled={loading || !input.trim()}>
                  Send
                </button>
              </form>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
