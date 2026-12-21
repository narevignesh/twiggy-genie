import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  PlusCircle,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wrench,
} from "lucide-react";
import { motion } from "framer-motion";
import { MainLayout } from "../layouts/MainLayout";
import { GenieMascot } from "../components/common/BrandLogo";
import { GlassCard } from "../components/common/UIComponents";
import { AI_PROMPT_SUGGESTIONS } from "../assets/dishVisuals";
import {
  chatWithAgent,
  deleteAgentSession,
  getAgentSession,
  listAgentSessions,
} from "../services/agentService";
import { normalizeApiError } from "../services/api";
import { useApp } from "../context/AppContext";

const CART_MUTATION_TOOLS = new Set(["add_to_cart", "place_order", "cancel_order"]);

export default function AIChat() {
  const { refreshCart, showToast } = useApp();

  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [errorBanner, setErrorBanner] = useState(null);
  const [pendingConfirmationId, setPendingConfirmationId] = useState(null);
  const [modelName, setModelName] = useState("gemini-3.5-flash-lite");

  const loadSessionsList = useCallback(async () => {
    try {
      const data = await listAgentSessions();
      const items = data.items || [];
      setSessions(items);
      return items;
    } catch {
      return [];
    }
  }, []);

  const openSession = useCallback(async (sessionId) => {
    try {
      const detail = await getAgentSession(sessionId);
      setActiveSessionId(detail.session_id);
      setMessages(detail.messages || []);
      setPendingConfirmationId(detail.pending_confirmation_id || null);
      setErrorBanner(null);
    } catch (err) {
      setErrorBanner(normalizeApiError(err).message);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    async function init() {
      const items = await loadSessionsList();
      if (mounted && items.length > 0) {
        await openSession(items[0].session_id);
      }
    }
    init();
    return () => {
      mounted = false;
    };
  }, [loadSessionsList, openSession]);

  const startNewSession = () => {
    setActiveSessionId(null);
    setMessages([]);
    setPendingConfirmationId(null);
    setErrorBanner(null);
  };

  const handleDeleteSession = async (sessionId) => {
    try {
      await deleteAgentSession(sessionId);
      if (activeSessionId === sessionId) {
        startNewSession();
      }
      await loadSessionsList();
      showToast("Session deleted", "Conversation removed.", "info");
    } catch (err) {
      setErrorBanner(normalizeApiError(err).message);
    }
  };

  const sendMessage = async (text) => {
    const cleaned = text.trim();
    if (!cleaned || sending) return;
    setErrorBanner(null);

    const optimisticUserMsg = {
      role: "user",
      content: cleaned,
      tools_called: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setInput("");
    setSending(true);

    try {
      const res = await chatWithAgent({
        message: cleaned,
        session_id: activeSessionId || undefined,
      });

      setActiveSessionId(res.session_id);
      setModelName(res.model || modelName);
      setPendingConfirmationId(res.pending_confirmation_id || null);

      const assistantEntry = {
        role: "assistant",
        content: res.reply,
        tools_called: res.tools_called || [],
        clarification_requested: res.clarification_requested,
        created_at: res.created_at,
      };
      setMessages((prev) => [...prev, assistantEntry]);

      const mutated = (res.tools_called || []).some(
        (t) => t.succeeded && CART_MUTATION_TOOLS.has(t.tool_name)
      );
      if (mutated) {
        await refreshCart();
      }
      await loadSessionsList();
    } catch (err) {
      const normalized = normalizeApiError(err);
      setErrorBanner(normalized.message);
      setMessages((prev) => prev.slice(0, -1));
      setInput(cleaned);
    } finally {
      setSending(false);
    }
  };

  return (
    <MainLayout>
      <div className="row g-4">
        {/* Left Mascot & Sessions Column */}
        <div className="col-lg-4">
          <GlassCard accent className="p-4 text-center h-100 d-flex flex-column justify-content-between">
            <div>
              <div className="d-flex justify-content-between align-items-center mb-2">
                <span className="tg-status-pill tg-status-pill--open">
                  ● Gemini + MCP Live
                </span>
                <button
                  type="button"
                  className="tg-btn tg-btn--glass tg-btn--sm"
                  onClick={startNewSession}
                >
                  <PlusCircle size={14} />
                  <span>New Chat</span>
                </button>
              </div>

              <GenieMascot size={170} />

              <h1 className="h4 fw-bold text-white mt-2 mb-1">Twiggy Genie Chat</h1>
              <p className="small tg-text-secondary mb-3">
                Model: <span className="tg-mono tg-text-lavender">{modelName}</span> · 8 MCP tools
              </p>

              {sessions.length > 0 && (
                <div className="text-start mb-3">
                  <div className="small fw-bold tg-text-lavender mb-2">Your Sessions</div>
                  <div className="d-flex flex-column gap-1" style={{ maxHeight: 150, overflowY: "auto" }}>
                    {sessions.slice(0, 6).map((sess) => (
                      <div
                        key={sess.session_id}
                        className="d-flex align-items-center justify-content-between gap-2 px-2 py-1 rounded-3"
                        style={{
                          background:
                            sess.session_id === activeSessionId
                              ? "rgba(124, 58, 237, 0.32)"
                              : "rgba(255,255,255,0.04)",
                        }}
                      >
                        <button
                          type="button"
                          className="btn btn-sm text-start text-white p-0 border-0 flex-grow-1 text-truncate"
                          onClick={() => openSession(sess.session_id)}
                        >
                          <span className="tg-mono small">{sess.session_id}</span>{" "}
                          <span className="tg-text-muted small">({sess.message_count})</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm p-0 border-0 text-secondary"
                          aria-label={`Delete session ${sess.session_id}`}
                          onClick={() => handleDeleteSession(sess.session_id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="tg-glass-card p-3 text-start small">
              <div className="fw-bold tg-text-lavender mb-1 d-flex align-items-center gap-1">
                <Sparkles size={14} />
                Enforced Guardrails
              </div>
              <div className="tg-text-muted">
                Preview-before-place required. Vague replies never place orders. Orders above ₹2,000 require explicit confirmation.
              </div>
            </div>
          </GlassCard>
        </div>

        {/* Right Chat Stream */}
        <div className="col-lg-8">
          <GlassCard className="p-3 p-md-4 d-flex flex-column" style={{ minHeight: 560 }}>
            <div className="d-flex justify-content-between align-items-center pb-3 mb-3 border-bottom border-secondary border-opacity-25 flex-wrap gap-2">
              <div>
                <div className="fw-bold text-white">AI Ordering Assistant</div>
                <div className="small tg-text-muted">
                  {activeSessionId ? `Session: ${activeSessionId}` : "New conversation"}
                </div>
              </div>
              <div className="d-flex gap-2">
                <Link to="/cart" className="tg-btn tg-btn--glass tg-btn--sm">
                  View Cart
                </Link>
                <Link to="/orders" className="tg-btn tg-btn--glass tg-btn--sm">
                  My Orders
                </Link>
              </div>
            </div>

            {pendingConfirmationId && (
              <div
                className="p-3 rounded-3 mb-3 d-flex align-items-center justify-content-between flex-wrap gap-2 small"
                style={{
                  background: "rgba(16, 185, 129, 0.14)",
                  border: "1px solid rgba(16, 185, 129, 0.38)",
                  color: "#a7f3d0",
                }}
              >
                <span>
                  Preview ready (<span className="tg-mono">{pendingConfirmationId}</span>). Explicit
                  confirmation required to place this order.
                </span>
                <button
                  type="button"
                  className="tg-btn tg-btn--warm tg-btn--sm"
                  disabled={sending}
                  onClick={() => sendMessage("Confirm order")}
                >
                  Confirm Order
                </button>
              </div>
            )}

            {errorBanner && (
              <div
                className="p-3 rounded-3 mb-3 d-flex align-items-center justify-content-between gap-2 small"
                role="alert"
                style={{
                  background: "rgba(244, 63, 94, 0.16)",
                  border: "1px solid rgba(244, 63, 94, 0.4)",
                  color: "#fecdd3",
                }}
              >
                <span className="d-inline-flex align-items-center gap-2">
                  <AlertCircle size={16} />
                  {errorBanner}
                </span>
                <button
                  type="button"
                  className="btn btn-sm btn-outline-light py-0"
                  onClick={() => setErrorBanner(null)}
                >
                  Dismiss
                </button>
              </div>
            )}

            <div className="flex-grow-1 d-flex flex-column gap-3 overflow-auto mb-3 pe-1">
              {messages.length === 0 && (
                <div className="text-center my-auto py-4 small tg-text-muted">
                  Ask Twiggy Genie to find restaurants, inspect menus, add dishes to your cart,
                  preview totals, or track an order.
                </div>
              )}

              {messages.map((msg, idx) => {
                const isUser = msg.role === "user";
                return (
                  <motion.div
                    key={`${msg.role}-${idx}`}
                    initial={{ opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    className={`d-flex flex-column ${isUser ? "align-items-end" : "align-items-start"}`}
                  >
                    <div
                      className="p-3"
                      style={{
                        maxWidth: "85%",
                        borderRadius: 18,
                        background: isUser
                          ? "linear-gradient(135deg, #7c3aed, #ec4899)"
                          : "rgba(255, 255, 255, 0.06)",
                        border: isUser ? "none" : "1px solid rgba(167, 139, 250, 0.25)",
                        color: "#f8f7ff",
                        fontSize: "0.92rem",
                        whiteSpace: "pre-wrap",
                      }}
                    >
                      {msg.content}
                    </div>

                    {!isUser && msg.tools_called?.length > 0 && (
                      <div className="d-flex flex-wrap gap-1 mt-2">
                        {msg.tools_called.map((tool, tIdx) => (
                          <span
                            key={`${tool.tool_name}-${tIdx}`}
                            className={`tg-status-pill ${
                              tool.blocked_by_guardrail
                                ? "tg-status-pill--warn"
                                : tool.succeeded
                                  ? "tg-status-pill--open"
                                  : "tg-status-pill--closed"
                            }`}
                            style={{ fontSize: "0.7rem" }}
                            title={tool.error_message || "Succeeded"}
                          >
                            {tool.blocked_by_guardrail ? (
                              <ShieldAlert size={11} />
                            ) : tool.succeeded ? (
                              <CheckCircle2 size={11} />
                            ) : (
                              <Wrench size={11} />
                            )}
                            <span className="tg-mono">{tool.tool_name}</span>
                          </span>
                        ))}
                      </div>
                    )}
                  </motion.div>
                );
              })}

              {sending && (
                <div className="d-flex justify-content-start">
                  <div
                    className="px-3 py-2 d-inline-flex align-items-center gap-2"
                    style={{
                      borderRadius: 16,
                      background: "rgba(255,255,255,0.06)",
                      border: "1px solid rgba(167,139,250,0.22)",
                    }}
                  >
                    <span className="small tg-text-lavender">Genie is calling MCP tools</span>
                    <span className="tg-typing-dots" aria-label="Typing indicator">
                      <span />
                      <span />
                      <span />
                    </span>
                  </div>
                </div>
              )}
            </div>

            <div className="d-flex flex-wrap gap-2 mb-3">
              {AI_PROMPT_SUGGESTIONS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="tg-chip"
                  disabled={sending}
                  onClick={() => sendMessage(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>

            <form
              className="d-flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
            >
              <input
                type="text"
                className="tg-input flex-grow-1"
                placeholder="Ask Genie for restaurants, veg dishes, cart actions, or tracking..."
                value={input}
                onChange={(e) => setInput(e.target.value)}
                aria-label="Chat message input"
              />
              <button
                type="submit"
                className="tg-btn tg-btn--primary"
                disabled={sending || !input.trim()}
                aria-label="Send message"
              >
                <Send size={17} />
                <span className="d-none d-sm-inline">{sending ? "Sending" : "Send"}</span>
              </button>
            </form>
          </GlassCard>
        </div>
      </div>
    </MainLayout>
  );
}
