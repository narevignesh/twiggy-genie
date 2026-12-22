import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FastForward,
  PackageCheck,
  Truck,
  XCircle,
} from "lucide-react";
import { motion } from "framer-motion";
import { MainLayout } from "../layouts/MainLayout";
import { ActionButton, GlassCard } from "../components/common/UIComponents";
import {
  cancelOrder,
  getOrderTracking,
  streamOrderTracking,
  updateOrderStatus,
} from "../services/orderService";
import { normalizeApiError } from "../services/api";
import { useApp } from "../context/AppContext";

const LIFECYCLE_STEPS = [
  { key: "PLACED", label: "Placed", icon: PackageCheck },
  { key: "ACCEPTED", label: "Accepted", icon: CheckCircle2 },
  { key: "PREPARING", label: "Preparing", icon: Clock },
  { key: "OUT_FOR_DELIVERY", label: "Out for Delivery", icon: Truck },
  { key: "DELIVERED", label: "Delivered", icon: CheckCircle2 },
];

const NEXT_STATUS_MAP = {
  PLACED: "ACCEPTED",
  ACCEPTED: "PREPARING",
  PREPARING: "OUT_FOR_DELIVERY",
  OUT_FOR_DELIVERY: "DELIVERED",
};

export default function OrderTracking() {
  const { orderId } = useParams();
  const { showToast } = useApp();

  const [order, setOrder] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);

  const loadTracking = useCallback(
    async ({ silent = false } = {}) => {
      if (!silent) setLoading(true);
      setError(null);
      try {
        const data = await getOrderTracking(orderId);
        setOrder(data);
      } catch (err) {
        setError(normalizeApiError(err).message);
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [orderId]
  );

  useEffect(() => {
    loadTracking();
    const controller = new AbortController();
    streamOrderTracking(
      orderId,
      (eventName, data) => {
        if (eventName === "tracking" && data) {
          setOrder(data);
          setLoading(false);
        }
      },
      controller.signal
    ).catch(() => {});
    return () => controller.abort();
  }, [loadTracking, orderId]);

  const handleAdvanceStatus = async () => {
    if (!order || actionBusy) return;
    const nextStatus = NEXT_STATUS_MAP[order.status];
    if (!nextStatus) return;

    setActionBusy(true);
    try {
      await updateOrderStatus(order.order_id, {
        status: nextStatus,
        note: `Simulated lifecycle transition to ${nextStatus}`,
      });
      await loadTracking({ silent: true });
      showToast("Status Updated", `Order is now ${nextStatus.replaceAll("_", " ")}.`, "success");
    } catch (err) {
      showToast("Update Failed", normalizeApiError(err).message, "warn");
    } finally {
      setActionBusy(false);
    }
  };

  const handleCancelOrder = async () => {
    if (!order || actionBusy) return;
    setActionBusy(true);
    try {
      await cancelOrder(order.order_id, { reason: "Cancelled by user on tracking view" });
      await loadTracking({ silent: true });
      showToast("Order Cancelled", `Order #${order.order_id} cancelled.`, "info");
    } catch (err) {
      showToast("Cancellation Failed", normalizeApiError(err).message, "warn");
    } finally {
      setActionBusy(false);
    }
  };

  if (loading) {
    return (
      <MainLayout>
        <GlassCard className="p-4 text-center">
          <div className="spinner-border text-warning mb-2" role="status" />
          <div className="small tg-text-muted">Loading tracking details...</div>
        </GlassCard>
      </MainLayout>
    );
  }

  if (error || !order) {
    return (
      <MainLayout>
        <div className="mb-3">
          <Link to="/orders" className="tg-btn tg-btn--glass tg-btn--sm">
            <ArrowLeft size={16} />
            <span>Back to Orders</span>
          </Link>
        </div>
        <GlassCard className="p-4 text-center">
          <div className="d-inline-flex align-items-center gap-2 text-danger">
            <AlertCircle size={18} />
            <span>{error || "Order not found."}</span>
          </div>
        </GlassCard>
      </MainLayout>
    );
  }

  const isCancelled = order.status === "CANCELLED";
  const canCancel = order.status === "PLACED" || order.status === "ACCEPTED";
  const nextStatus = NEXT_STATUS_MAP[order.status];
  const currentIdx = LIFECYCLE_STEPS.findIndex((s) => s.key === order.status);
  const progressPct = isCancelled
    ? 100
    : currentIdx >= 0
      ? ((currentIdx + 1) / LIFECYCLE_STEPS.length) * 100
      : 20;

  return (
    <MainLayout>
      <div className="mb-3 d-flex justify-content-between align-items-center flex-wrap gap-2">
        <Link to="/orders" className="tg-btn tg-btn--glass tg-btn--sm">
          <ArrowLeft size={16} />
          <span>Back to Orders</span>
        </Link>

        <div className="d-flex gap-2 flex-wrap">
          {nextStatus && !isCancelled && (
            <ActionButton
              variant="glass"
              size="sm"
              disabled={actionBusy}
              onClick={handleAdvanceStatus}
            >
              <FastForward size={14} />
              <span>Simulate → {nextStatus.replaceAll("_", " ")}</span>
            </ActionButton>
          )}
          {canCancel && (
            <ActionButton
              variant="glass"
              size="sm"
              disabled={actionBusy}
              onClick={handleCancelOrder}
            >
              <XCircle size={14} color="#fda4af" />
              <span>Cancel Order</span>
            </ActionButton>
          )}
        </div>
      </div>

      <GlassCard accent className="p-4 p-md-5 mb-4">
        <div className="d-flex justify-content-between align-items-start flex-wrap gap-3 mb-4">
          <div>
            <span
              className={`tg-status-pill mb-2 ${
                isCancelled
                  ? "tg-status-pill--closed"
                  : order.status === "DELIVERED"
                    ? "tg-status-pill--open"
                    : "tg-status-pill--warn"
              }`}
            >
              {order.status.replaceAll("_", " ")}
              {order.simulated_tracking ? " · Simulated Status Tracking" : ""}
            </span>
            <h1 className="h3 fw-bold text-white mb-1">
              Tracking <span className="tg-mono">#{order.order_id}</span>
            </h1>
            <div className="small tg-text-lavender">
              {order.restaurant_name} · {new Date(order.created_at).toLocaleString()}
            </div>
          </div>

          <div className="tg-glass-card p-3 text-end">
            <div className="small tg-text-muted">Estimated Delivery</div>
            <div className="h5 fw-bold text-warning mb-0">
              {order.eta?.eta_minutes} mins
            </div>
          </div>
        </div>

        {!isCancelled && (
          <div className="position-relative mb-4 pt-2">
            <div
              style={{
                height: 6,
                borderRadius: 999,
                background: "rgba(255,255,255,0.1)",
                overflow: "hidden",
              }}
            >
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${progressPct}%` }}
                transition={{ duration: 0.7, ease: "easeOut" }}
                style={{
                  height: "100%",
                  background: "linear-gradient(90deg, #7c3aed, #ec4899, #22c55e)",
                }}
              />
            </div>

            <div className="row g-2 mt-3">
              {LIFECYCLE_STEPS.map((step, idx) => {
                const Icon = step.icon;
                const completed = idx <= currentIdx;
                return (
                  <div className="col-6 col-md" key={step.key}>
                    <div
                      className="tg-glass-card p-3 h-100"
                      style={{
                        borderColor: completed
                          ? "rgba(52, 211, 153, 0.45)"
                          : "rgba(167, 139, 250, 0.16)",
                      }}
                    >
                      <div className="d-flex align-items-center gap-2 mb-1">
                        <Icon size={16} color={completed ? "#34d399" : "#8b85ad"} />
                        <span className="fw-bold small text-white">{step.label}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <GlassCard className="p-3 mb-3">
          <div className="d-flex align-items-center justify-content-between flex-wrap gap-2">
            <div>
              <div className="fw-bold text-white">Persisted Status History</div>
              <div className="small tg-text-secondary">
                {order.refund_supported
                  ? "Refunds supported"
                  : "Live courier GPS and online refunds are not implemented in this backend."}
              </div>
            </div>
            <span className="fw-bold text-warning">Total: ₹{order.grand_total}</span>
          </div>

          <div className="mt-3 d-flex flex-column gap-2 small">
            {order.status_history?.map((entry, index) => (
              <div
                key={`${entry.status}-${index}`}
                className="d-flex justify-content-between align-items-start flex-wrap gap-2 border-top border-secondary border-opacity-25 pt-2"
              >
                <div>
                  <span className="fw-semibold text-white">
                    {entry.status.replaceAll("_", " ")}
                  </span>
                  {entry.note && <span className="tg-text-muted ms-2">— {entry.note}</span>}
                </div>
                <span className="tg-text-muted">
                  {new Date(entry.changed_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </GlassCard>
      </GlassCard>
    </MainLayout>
  );
}
