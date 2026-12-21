import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AlertCircle, ArrowRight, RotateCcw, XCircle } from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { ActionButton, GlassCard } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { cancelOrder, listOrders } from "../services/orderService";
import { normalizeApiError } from "../services/api";

const LIFECYCLE_STEPS = [
  { key: "PLACED", label: "Placed" },
  { key: "ACCEPTED", label: "Accepted" },
  { key: "PREPARING", label: "Preparing" },
  { key: "OUT_FOR_DELIVERY", label: "Out for Delivery" },
  { key: "DELIVERED", label: "Delivered" },
];

export default function Orders() {
  const navigate = useNavigate();
  const { addToCart, showToast } = useApp();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [cancellingId, setCancellingId] = useState(null);

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listOrders({ page: 1, page_size: 20 });
      setOrders(data.items || []);
    } catch (err) {
      setError(normalizeApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const handleCancel = async (orderId) => {
    if (cancellingId) return;
    setCancellingId(orderId);
    try {
      await cancelOrder(orderId, { reason: "Cancelled by user from Orders page" });
      showToast("Order Cancelled", `Order #${orderId} has been cancelled.`, "info");
      await loadOrders();
    } catch (err) {
      showToast("Cancellation Failed", normalizeApiError(err).message, "warn");
    } finally {
      setCancellingId(null);
    }
  };

  const handleReorder = async (order) => {
    const first = order.items?.[0];
    if (!first) return;
    const res = await addToCart({
      dishId: first.dish_id,
      restaurantId: order.restaurant_id,
      quantity: first.quantity,
      dishName: first.name,
    });
    if (res.ok) {
      navigate("/cart");
    }
  };

  return (
    <MainLayout>
      <div className="d-flex align-items-center justify-content-between flex-wrap gap-2 mb-4">
        <div>
          <h1 className="h3 fw-bold text-white mb-1">My Orders</h1>
          <p className="small tg-text-muted mb-0">
            Persisted order snapshots and simulated tracking history
          </p>
        </div>
        <span className="tg-status-pill tg-status-pill--info">
          {orders.length} Order{orders.length === 1 ? "" : "s"}
        </span>
      </div>

      {loading ? (
        <GlassCard className="p-4 text-center">
          <div className="spinner-border text-warning mb-2" role="status" />
          <div className="small tg-text-muted">Loading order history...</div>
        </GlassCard>
      ) : error ? (
        <GlassCard className="p-4 text-center">
          <div className="d-inline-flex align-items-center gap-2 text-danger mb-2">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
          <div>
            <button type="button" className="tg-btn tg-btn--primary tg-btn--sm" onClick={loadOrders}>
              Retry
            </button>
          </div>
        </GlassCard>
      ) : orders.length === 0 ? (
        <GlassCard accent className="p-5 text-center">
          <h2 className="h5 fw-bold text-white mb-2">No orders placed yet</h2>
          <p className="small tg-text-muted mb-4">
            Browse restaurants or ask AI Genie to prepare your first order.
          </p>
          <Link to="/home" className="tg-btn tg-btn--warm">
            Browse Restaurants
          </Link>
        </GlassCard>
      ) : (
        <div className="d-flex flex-column gap-3">
          {orders.map((order) => {
            const isDelivered = order.status === "DELIVERED";
            const isCancelled = order.status === "CANCELLED";
            const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";
            const currentIdx = LIFECYCLE_STEPS.findIndex((s) => s.key === order.status);
            const progressPct = isCancelled
              ? 100
              : currentIdx >= 0
                ? Math.round(((currentIdx + 1) / LIFECYCLE_STEPS.length) * 100)
                : 20;

            return (
              <GlassCard key={order.order_id} interactive className="p-4">
                <div className="d-flex align-items-start justify-content-between flex-wrap gap-2 mb-3">
                  <div>
                    <div className="d-flex align-items-center gap-2 flex-wrap">
                      <span className="tg-mono fw-bold text-white">#{order.order_id}</span>
                      <span
                        className={`tg-status-pill ${
                          isCancelled
                            ? "tg-status-pill--closed"
                            : isDelivered
                              ? "tg-status-pill--open"
                              : "tg-status-pill--warn"
                        }`}
                      >
                        {order.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    <div className="small tg-text-lavender mt-1">
                      {order.restaurant_name} · {order.restaurant_city}
                    </div>
                    <div className="small tg-text-muted">
                      {new Date(order.created_at).toLocaleString()}
                    </div>
                  </div>

                  <div className="text-sm-end">
                    <div className="h5 fw-bold text-warning mb-1">₹{order.grand_total}</div>
                    <div className="small tg-text-muted">
                      ETA: {order.eta?.eta_minutes} min
                    </div>
                  </div>
                </div>

                {!isCancelled && (
                  <div className="mb-3">
                    <div
                      className="progress"
                      style={{ height: 7, background: "rgba(255,255,255,0.08)", borderRadius: 999 }}
                    >
                      <div
                        className="progress-bar"
                        style={{
                          width: `${progressPct}%`,
                          background: "linear-gradient(90deg, #8b5cf6, #ec4899, #22c55e)",
                        }}
                      />
                    </div>
                    <div className="d-flex justify-content-between mt-2 small tg-text-muted">
                      {LIFECYCLE_STEPS.map((step, idx) => (
                        <span
                          key={step.key}
                          className={idx <= currentIdx ? "text-white fw-semibold" : ""}
                          style={{ fontSize: "0.72rem" }}
                        >
                          {step.label}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 pt-2 border-top border-secondary border-opacity-25">
                  <div className="small tg-text-secondary">
                    {order.items.map((item) => `${item.quantity}× ${item.name}`).join(" · ")}
                  </div>

                  <div className="d-flex flex-wrap gap-2">
                    {canCancel && (
                      <ActionButton
                        variant="glass"
                        size="sm"
                        disabled={cancellingId === order.order_id}
                        onClick={() => handleCancel(order.order_id)}
                      >
                        <XCircle size={14} color="#fda4af" />
                        <span>
                          {cancellingId === order.order_id ? "Cancelling..." : "Cancel"}
                        </span>
                      </ActionButton>
                    )}
                    <ActionButton
                      variant="glass"
                      size="sm"
                      onClick={() => handleReorder(order)}
                    >
                      <RotateCcw size={14} />
                      <span>Reorder</span>
                    </ActionButton>
                    <Link
                      to={`/orders/${order.order_id}/tracking`}
                      className="tg-btn tg-btn--primary tg-btn--sm"
                    >
                      <span>Track Order</span>
                      <ArrowRight size={14} />
                    </Link>
                  </div>
                </div>
              </GlassCard>
            );
          })}
        </div>
      )}
    </MainLayout>
  );
}
