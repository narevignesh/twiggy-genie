import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { ActionButton, GlassCard } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { getFoodVisual } from "../assets/dishVisuals";
import { placeOrder, previewOrder } from "../services/orderService";
import { normalizeApiError } from "../services/api";

export default function OrderPreview() {
  const navigate = useNavigate();
  const { profile, refreshCart, showToast } = useApp();

  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [previewError, setPreviewError] = useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [highValueConfirmed, setHighValueConfirmed] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [placeError, setPlaceError] = useState(null);
  const requestIdRef = useRef(0);

  const loadPreview = useCallback(async () => {
    const reqId = ++requestIdRef.current;
    setLoading(true);
    setPreviewError(null);
    setPlaceError(null);
    setConfirmed(false);
    setHighValueConfirmed(false);
    try {
      const payload = {};
      if (profile?.delivery_address) {
        payload.delivery_address = profile.delivery_address;
      }
      if (profile?.lat !== undefined && profile?.lat !== null && profile?.lng !== null) {
        payload.lat = profile.lat;
        payload.lng = profile.lng;
      }
      const data = await previewOrder(payload);
      if (reqId === requestIdRef.current) {
        setPreview(data);
      }
    } catch (err) {
      if (reqId === requestIdRef.current) {
        setPreview(null);
        setPreviewError(normalizeApiError(err).message);
      }
    } finally {
      if (reqId === requestIdRef.current) {
        setLoading(false);
      }
    }
  }, [profile]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadPreview();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      requestIdRef.current += 1;
    };
  }, [loadPreview]);

  const handlePlaceOrder = async () => {
    if (!preview || placing) return;
    if (!confirmed) {
      showToast("Confirmation required", "Please confirm the order summary checkbox.", "warn");
      return;
    }
    if (preview.requires_explicit_confirmation && !highValueConfirmed) {
      showToast(
        "High-value confirmation required",
        `Orders strictly above ₹${preview.confirmation_threshold_inr} require explicit high-value authorization.`,
        "warn"
      );
      return;
    }

    setPlacing(true);
    setPlaceError(null);
    try {
      const created = await placeOrder({
        confirmation_id: preview.confirmation_id,
        explicit_confirmed: preview.requires_explicit_confirmation ? highValueConfirmed : true,
      });
      await refreshCart();
      showToast("Order Placed", `Order #${created.order_id} created successfully.`, "success");
      navigate(`/orders/${created.order_id}/tracking`, { replace: true });
    } catch (err) {
      const msg = normalizeApiError(err).message;
      setPlaceError(msg);
      showToast("Order placement failed", msg, "warn");
    } finally {
      setPlacing(false);
    }
  };

  return (
    <MainLayout>
      <div className="row justify-content-center">
        <div className="col-lg-8">
          <GlassCard accent className="p-4 p-md-5">
            <div className="d-flex align-items-center justify-content-between flex-wrap gap-3 mb-4">
              <div className="d-flex align-items-center gap-3">
                <div
                  style={{
                    width: 52,
                    height: 52,
                    borderRadius: 16,
                    background: "rgba(16, 185, 129, 0.16)",
                    border: "1px solid rgba(16, 185, 129, 0.4)",
                    display: "grid",
                    placeItems: "center",
                  }}
                >
                  <ShieldCheck size={28} color="#34d399" />
                </div>
                <div>
                  <h1 className="h3 fw-bold text-white mb-0">Order Preview &amp; Guardrails</h1>
                  <div className="small tg-text-muted">
                    Verified live against MongoDB prices, diet, allergens &amp; budget · No order placed yet
                  </div>
                </div>
              </div>

              {preview && (
                <span className="tg-status-pill tg-status-pill--info">
                  {preview.total_quantity} Item{preview.total_quantity === 1 ? "" : "s"}
                </span>
              )}
            </div>

            {loading ? (
              <div className="text-center py-5">
                <div className="spinner-border text-warning mb-2" role="status" />
                <div className="small tg-text-muted">
                  Validating dietary restrictions, allergens, budget &amp; live prices...
                </div>
              </div>
            ) : previewError ? (
              <div className="py-3">
                <div
                  className="p-3 rounded-4 mb-4 d-flex align-items-start gap-2 small"
                  role="alert"
                  style={{
                    background: "rgba(244, 63, 94, 0.16)",
                    border: "1px solid rgba(244, 63, 94, 0.4)",
                    color: "#fecdd3",
                  }}
                >
                  <AlertCircle size={18} className="flex-shrink-0 mt-1" />
                  <div>
                    <div className="fw-bold mb-1">Preview Rejected by Backend Guardrails</div>
                    <div>{previewError}</div>
                  </div>
                </div>
                <div className="d-flex flex-wrap gap-2">
                  <Link to="/cart" className="tg-btn tg-btn--primary">
                    Return to Cart
                  </Link>
                  <Link to="/profile" className="tg-btn tg-btn--glass">
                    Review Diet / Allergen / Budget Profile
                  </Link>
                  <button
                    type="button"
                    className="tg-btn tg-btn--glass"
                    onClick={loadPreview}
                  >
                    <RefreshCw size={15} />
                    <span>Retry Preview</span>
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="tg-glass-card p-3 mb-3">
                  <div className="d-flex justify-content-between align-items-center mb-2 flex-wrap gap-2">
                    <div className="small fw-bold tg-text-lavender">
                      ORDER SUMMARY · {preview.restaurant.name} ({preview.restaurant.city})
                    </div>
                    <span className="small tg-mono tg-text-muted">
                      Token: {preview.confirmation_id}
                    </span>
                  </div>

                  {preview.items.map((item) => {
                    const img = getFoodVisual({
                      cuisine: preview.restaurant.cuisine,
                      name: item.name,
                    });
                    return (
                      <div
                        key={item.dish_id}
                        className="d-flex align-items-center justify-content-between py-2 border-bottom border-secondary border-opacity-25"
                      >
                        <div className="d-flex align-items-center gap-3">
                          <img
                            src={img}
                            alt={item.name}
                            style={{ width: 48, height: 48, borderRadius: 12, objectFit: "cover" }}
                          />
                          <div>
                            <div className="fw-semibold text-white">{item.name}</div>
                            <div className="small tg-text-muted">
                              Qty {item.quantity} × ₹{item.unit_price}
                            </div>
                          </div>
                        </div>
                        <div className="fw-bold text-white">₹{item.item_subtotal}</div>
                      </div>
                    );
                  })}

                  <div className="pt-3 d-flex flex-column gap-1 small">
                    <div className="d-flex justify-content-between tg-text-secondary">
                      <span>Subtotal</span>
                      <span>₹{preview.subtotal}</span>
                    </div>
                    <div className="d-flex justify-content-between tg-text-secondary">
                      <span>Delivery Fee</span>
                      <span>{preview.delivery_fee === 0 ? "FREE" : `₹${preview.delivery_fee}`}</span>
                    </div>
                    <div className="d-flex justify-content-between h5 fw-bold text-warning pt-2 mb-0">
                      <span>Grand Total ({preview.currency})</span>
                      <span>₹{preview.grand_total}</span>
                    </div>
                  </div>
                </div>

                <div className="tg-glass-card p-3 mb-3 d-flex align-items-center justify-content-between flex-wrap gap-2">
                  <div className="d-flex align-items-center gap-2">
                    <Clock size={22} color="#34d399" />
                    <div>
                      <div className="small tg-text-muted">Estimated Delivery Time</div>
                      <div className="fw-bold text-white">
                        {preview.eta.eta_minutes} mins ({preview.eta.eta_basis.replaceAll("_", " ")})
                      </div>
                    </div>
                  </div>
                  <div className="small tg-text-lavender text-end">
                    {preview.delivery_address
                      ? `Delivering to: ${preview.delivery_address}`
                      : `City: ${preview.restaurant.city}`}
                  </div>
                </div>

                {preview.requires_explicit_confirmation && (
                  <div
                    className="p-3 rounded-4 mb-3 small"
                    style={{
                      background: "rgba(249, 115, 22, 0.14)",
                      border: "1px solid rgba(249, 115, 22, 0.42)",
                      color: "#fed7aa",
                    }}
                  >
                    <div className="d-flex align-items-start gap-2 mb-2">
                      <AlertTriangle size={18} className="flex-shrink-0 mt-1" />
                      <div>
                        <strong>High-Value Confirmation Guardrail:</strong>{" "}
                        {preview.confirmation_reason ||
                          `Order total strictly exceeds ₹${preview.confirmation_threshold_inr}.`}
                      </div>
                    </div>
                    <label htmlFor="preview-high-value-confirm" className="d-flex align-items-center gap-2 text-white">
                      <input
                        id="preview-high-value-confirm"
                        name="highValueConfirmed"
                        type="checkbox"
                        className="form-check-input mt-0"
                        checked={highValueConfirmed}
                        onChange={(e) => setHighValueConfirmed(e.target.checked)}
                      />
                      <span>
                        I explicitly authorize placing this high-value order of ₹{preview.grand_total}.
                      </span>
                    </label>
                  </div>
                )}

                {placeError && (
                  <div
                    className="p-3 rounded-3 mb-3 d-flex align-items-start gap-2 small"
                    role="alert"
                    style={{
                      background: "rgba(244, 63, 94, 0.16)",
                      border: "1px solid rgba(244, 63, 94, 0.42)",
                      color: "#fecdd3",
                    }}
                  >
                    <AlertCircle size={16} className="flex-shrink-0 mt-1" />
                    <div>{placeError}</div>
                  </div>
                )}

                <label htmlFor="preview-order-confirm" className="d-flex align-items-center gap-2 mb-4 small text-white">
                  <input
                    id="preview-order-confirm"
                    name="orderConfirmed"
                    type="checkbox"
                    className="form-check-input mt-0"
                    checked={confirmed}
                    onChange={(e) => setConfirmed(e.target.checked)}
                  />
                  <span>
                    I confirm my order details, dietary compatibility, and total amount of ₹
                    {preview.grand_total}.
                  </span>
                </label>

                <div className="d-flex flex-wrap gap-2 justify-content-between">
                  <div className="d-flex gap-2">
                    <Link to="/cart" className="tg-btn tg-btn--glass">
                      Edit Cart
                    </Link>
                    <button
                      type="button"
                      className="tg-btn tg-btn--glass"
                      onClick={loadPreview}
                      disabled={placing}
                    >
                      <RefreshCw size={15} />
                      <span>Refresh Preview</span>
                    </button>
                  </div>
                  <ActionButton
                    variant="warm"
                    disabled={placing}
                    onClick={handlePlaceOrder}
                  >
                    <CheckCircle2 size={18} />
                    <span>{placing ? "Placing Order..." : "Confirm & Place Order"}</span>
                  </ActionButton>
                </div>
              </>
            )}
          </GlassCard>
        </div>
      </div>
    </MainLayout>
  );
}
