import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Loader2,
  PlusCircle,
  Send,
  ShieldAlert,
  ShoppingBag,
  Sparkles,
  Trash2,
  Truck,
  Wrench,
} from "lucide-react";
import { motion } from "framer-motion";
import { MainLayout } from "../layouts/MainLayout";
import { GenieMascot } from "../components/common/BrandLogo";
import { GlassCard, SafeMarkdown } from "../components/common/UIComponents";
import { AI_PROMPT_SUGGESTIONS } from "../assets/dishVisuals";
import {
  deleteAgentSession,
  getAgentSession,
  listAgentSessions,
  streamChatWithAgent,
} from "../services/agentService";
import { listOrders, streamOrderTracking } from "../services/orderService";
import { normalizeApiError } from "../services/api";
import { useApp } from "../context/AppContext";

const CART_MUTATION_TOOLS = new Set(["add_to_cart", "place_order", "cancel_order"]);

const FRIENDLY_TOOL_LABELS = {
  search_restaurants: "Finding restaurants",
  get_menu: "Browsing the menu",
  add_to_cart: "Updating your cart",
  view_cart: "Checked your cart",
  preview_order: "Preparing your order preview",
  place_order: "Placing your order",
  track_order: "Checking order status",
  cancel_order: "Cancelling order",
};

const ACTIVE_CART_SUGGESTIONS = [
  "Preview my order",
  "Place this order",
  "View my cart",
  "Find vegetarian restaurants in Bengaluru",
];

const EMPTY_CART_SUGGESTIONS = [
  ...AI_PROMPT_SUGGESTIONS.filter((p) => p !== "Preview my order"),
  "Recommend a veg dish under ₹400 in Bengaluru",
];

function getFriendlyToolLabel(toolName) {
  return FRIENDLY_TOOL_LABELS[toolName] || "Working on your request";
}

export default function AIChat() {
  const { cart, refreshCart, showToast } = useApp();

  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [streamStatus, setStreamStatus] = useState("");
  const [liveReply, setLiveReply] = useState("");
  const [liveTools, setLiveTools] = useState([]);
  const [activeOrder, setActiveOrder] = useState(null);
  const [errorBanner, setErrorBanner] = useState(null);
  const [pendingConfirmationId, setPendingConfirmationId] = useState(null);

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

  const refreshLatestActiveOrder = useCallback(async () => {
    try {
      const orderPage = await listOrders({ page: 1, page_size: 1 });
      const latest = orderPage.items?.[0] || null;
      setActiveOrder(latest);
    } catch {
      // Ignore silent active-order background lookup errors
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    async function init() {
      const items = await loadSessionsList();
      if (mounted && items.length > 0) {
        await openSession(items[0].session_id);
      }
      if (mounted) {
        await refreshLatestActiveOrder();
      }
    }
    init();
    return () => {
      mounted = false;
    };
  }, [loadSessionsList, openSession, refreshLatestActiveOrder]);

  useEffect(() => {
    if (!activeOrder?.order_id) return undefined;
    if (activeOrder.status === "DELIVERED" || activeOrder.status === "CANCELLED") {
      return undefined;
    }
    const controller = new AbortController();
    streamOrderTracking(
      activeOrder.order_id,
      (eventName, data) => {
        if (eventName === "tracking" && data) {
          setActiveOrder(data);
        }
      },
      controller.signal
    ).catch(() => {});
    return () => controller.abort();
  }, [activeOrder?.order_id, activeOrder?.status]);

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
    setStreamStatus("Connecting to your AI Food Assistant...");
    setLiveReply("");
    setLiveTools([]);

    let completedResponse = null;

    try {
      await streamChatWithAgent(
        {
          message: cleaned,
          session_id: activeSessionId || undefined,
        },
        (eventName, payload) => {
          if (eventName === "status") {
            if (payload?.phase === "connecting_mcp") {
              setStreamStatus("Preparing your assistant...");
            } else if (payload?.phase === "thinking") {
              setStreamStatus("Finding the best options for you...");
            }
          } else if (eventName === "tool_start") {
            const tName = payload?.tool_name || "tool";
            setStreamStatus(`${getFriendlyToolLabel(tName)}...`);
            setLiveTools((prev) => [
              ...prev,
              {
                tool_name: tName,
                arguments: payload?.arguments || {},
                pending: true,
                succeeded: false,
                blocked_by_guardrail: false,
              },
            ]);
          } else if (eventName === "tool_result") {
            setLiveTools((prev) => {
              const next = [...prev];
              const idx = next.findIndex(
                (item) => item.pending && item.tool_name === payload?.tool_name
              );
              const finalized = { ...payload, pending: false };
              if (idx >= 0) {
                next[idx] = finalized;
              } else {
                next.push(finalized);
              }
              return next;
            });
            if (payload?.succeeded && CART_MUTATION_TOOLS.has(payload.tool_name)) {
              refreshCart().catch(() => {});
            }
          } else if (eventName === "delta") {
            setStreamStatus("Genie is replying...");
            setLiveReply((prev) => prev + (payload?.text || ""));
          } else if (eventName === "done") {
            completedResponse = payload;
          } else if (eventName === "error") {
            throw new Error(payload?.detail || "AI assistant streaming failed.");
          }
        }
      );

      if (completedResponse) {
        setActiveSessionId(completedResponse.session_id);
        setPendingConfirmationId(completedResponse.pending_confirmation_id || null);

        const assistantEntry = {
          role: "assistant",
          content: completedResponse.reply,
          tools_called: completedResponse.tools_called || [],
          clarification_requested: completedResponse.clarification_requested,
          created_at: completedResponse.created_at,
        };
        setMessages((prev) => [...prev, assistantEntry]);
        setSending(false);
        setStreamStatus("");
        setLiveReply("");
        setLiveTools([]);

        const mutated = (completedResponse.tools_called || []).some(
          (t) => t.succeeded && CART_MUTATION_TOOLS.has(t.tool_name)
        );
        if (mutated) {
          refreshCart().catch(() => {});
          refreshLatestActiveOrder().catch(() => {});
        }
        loadSessionsList().catch(() => {});
      }
    } catch (err) {
      const normalized = normalizeApiError(err);
      setErrorBanner(normalized.message);
      setMessages((prev) => prev.slice(0, -1));
      setInput(cleaned);
    } finally {
      setSending(false);
      setStreamStatus("");
      setLiveReply("");
      setLiveTools([]);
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
                  ● AI Assistant Online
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
                Your AI Food Assistant
              </p>

              {sessions.length > 0 && (
                <div className="text-start mb-3">
                  <div className="small fw-bold tg-text-lavender mb-2">Your Chats</div>
                  <div className="d-flex flex-column gap-1" style={{ maxHeight: 150, overflowY: "auto" }}>
                    {sessions.slice(0, 6).map((sess, idx) => (
                      <div
                        key={sess.session_id}
                        className="d-flex align-items-center justify-content-between gap-2 px-2 py-1 rounded-3"
                        style={{
                          background:
                            sess.session_id === activeSessionId
                              ? "rgba(124, 92, 191, 0.24)"
                              : "var(--tg-bg-glass-soft)",
                        }}
                      >
                        <button
                          type="button"
                          className="btn btn-sm text-start text-white p-0 border-0 flex-grow-1 text-truncate"
                          onClick={() => openSession(sess.session_id)}
                        >
                          <span className="small fw-medium">Conversation {idx + 1}</span>{" "}
                          <span className="tg-text-muted small">({sess.message_count})</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm p-0 border-0 text-secondary"
                          aria-label={`Delete conversation ${idx + 1}`}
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

            {/* Live Cart Panel (M4) */}
            <div className="tg-glass-card p-3 text-start small mb-3">
              <div className="d-flex justify-content-between align-items-center mb-2">
                <div className="fw-bold text-white d-flex align-items-center gap-1">
                  <ShoppingBag size={14} color="#fbbf24" />
                  <span>Live Cart</span>
                </div>
                <Link to="/cart" className="small tg-text-lavender text-decoration-none">
                  {cart?.items?.length ? `${cart.item_count} items` : "Empty"}
                </Link>
              </div>
              {cart?.items?.length > 0 ? (
                <>
                  {cart.restaurant?.name && (
                    <div className="tg-text-muted mb-1 text-truncate">{cart.restaurant.name}</div>
                  )}
                  <div className="d-flex flex-column gap-1 mb-2" style={{ maxHeight: 110, overflowY: "auto" }}>
                    {cart.items.map((item) => (
                      <div key={item.dish_id} className="d-flex justify-content-between gap-2">
                        <span className="text-white text-truncate">
                          {item.name} × {item.quantity}
                        </span>
                        <span className="tg-text-lavender flex-shrink-0">₹{item.item_subtotal}</span>
                      </div>
                    ))}
                  </div>
                  <div className="d-flex justify-content-between align-items-center pt-2 border-top border-secondary border-opacity-25">
                    <span className="fw-semibold text-white">Total: ₹{cart.grand_total}</span>
                    <Link to="/order-preview" className="tg-btn tg-btn--warm tg-btn--sm py-1 px-2">
                      Preview
                    </Link>
                  </div>
                </>
              ) : (
                <div className="tg-text-muted">Items Genie adds to your cart appear here automatically.</div>
              )}
            </div>

            {activeOrder && (
              <div className="tg-glass-card p-3 text-start small mb-3">
                <div className="d-flex justify-content-between align-items-center mb-1">
                  <span className="fw-bold text-white d-flex align-items-center gap-1">
                    <Truck size={14} color="#34d399" />
                    <span>Live Order #{activeOrder.order_id}</span>
                  </span>
                  <span className="tg-status-pill tg-status-pill--open" style={{ fontSize: "0.68rem" }}>
                    {activeOrder.status?.replaceAll("_", " ")}
                  </span>
                </div>
                <div className="d-flex justify-content-between align-items-center tg-text-muted">
                  <span className="text-truncate">{activeOrder.restaurant_name}</span>
                  <Link
                    to={`/orders/${activeOrder.order_id}/tracking`}
                    className="tg-text-lavender text-decoration-none flex-shrink-0 ms-2"
                  >
                    Track →
                  </Link>
                </div>
              </div>
            )}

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
                <div className="fw-bold text-white">Your AI Food Assistant</div>
                <div className="small tg-text-muted">
                  {activeSessionId ? "Active conversation" : "New conversation"}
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
                className="p-3 rounded-3 mb-3 d-flex align-items-center justify-content-between flex-wrap gap-2 small tg-banner-confirm"
              >
                <span>
                  Your order preview is ready. Say &ldquo;place this order&rdquo; or click Confirm Order to proceed.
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
                      className={`p-3 ${isUser ? "tg-user-bubble" : "tg-assistant-bubble"}`}
                      style={{
                        maxWidth: "85%",
                        borderRadius: 18,
                        fontSize: "0.92rem",
                        whiteSpace: isUser ? "pre-wrap" : "normal",
                      }}
                    >
                      {isUser ? msg.content : <SafeMarkdown content={msg.content} />}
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
                            style={{ fontSize: "0.72rem" }}
                            title={tool.error_message || getFriendlyToolLabel(tool.tool_name)}
                          >
                            {tool.blocked_by_guardrail ? (
                              <ShieldAlert size={11} />
                            ) : tool.succeeded ? (
                              <CheckCircle2 size={11} />
                            ) : (
                              <Wrench size={11} />
                            )}
                            <span>{getFriendlyToolLabel(tool.tool_name)}</span>
                          </span>
                        ))}
                      </div>
                    )}
                  </motion.div>
                );
              })}

              {sending && (
                <div className="d-flex flex-column align-items-start gap-2">
                  <div
                    className="p-3 tg-assistant-bubble"
                    style={{
                      maxWidth: "85%",
                      borderRadius: 18,
                      fontSize: "0.92rem",
                    }}
                  >
                    {liveReply ? (
                      <SafeMarkdown content={liveReply} />
                    ) : (
                      <div className="d-inline-flex align-items-center gap-2">
                        <Loader2 size={14} className="spin" />
                        <span className="small tg-text-lavender">
                          {streamStatus || "Working on your request"}
                        </span>
                        <span className="tg-typing-dots" aria-label="Typing indicator">
                          <span />
                          <span />
                          <span />
                        </span>
                      </div>
                    )}
                  </div>
                  {liveTools.length > 0 && (
                    <div className="d-flex flex-wrap gap-1">
                      {liveTools.map((tool, tIdx) => (
                        <span
                          key={`live-${tool.tool_name}-${tIdx}`}
                          className={`tg-status-pill ${
                            tool.pending
                              ? "tg-status-pill--warn"
                              : tool.blocked_by_guardrail
                                ? "tg-status-pill--warn"
                                : tool.succeeded
                                  ? "tg-status-pill--open"
                                  : "tg-status-pill--closed"
                          }`}
                          style={{ fontSize: "0.72rem" }}
                        >
                          {tool.pending ? (
                            <Loader2 size={11} />
                          ) : tool.blocked_by_guardrail ? (
                            <ShieldAlert size={11} />
                          ) : tool.succeeded ? (
                            <CheckCircle2 size={11} />
                          ) : (
                            <Wrench size={11} />
                          )}
                          <span>{getFriendlyToolLabel(tool.tool_name)}</span>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="d-flex flex-wrap gap-2 mb-3">
              {(cart?.items?.length > 0 ? ACTIVE_CART_SUGGESTIONS : EMPTY_CART_SUGGESTIONS).map((prompt) => (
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
                id="ai-chat-message"
                name="message"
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
