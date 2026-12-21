import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Minus, Plus, ShoppingBag, Trash2 } from "lucide-react";
import { motion } from "framer-motion";
import { MainLayout } from "../layouts/MainLayout";
import { ActionButton, GlassCard } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { getFoodVisual } from "../assets/dishVisuals";

export default function Cart() {
  const navigate = useNavigate();
  const {
    cart,
    cartItems,
    cartLoading,
    subtotal,
    deliveryFee,
    grandTotal,
    refreshCart,
    updateCartItem,
    removeCartItem,
    clearCart,
  } = useApp();

  useEffect(() => {
    refreshCart();
  }, [refreshCart]);

  const restaurant = cart?.restaurant;

  return (
    <MainLayout>
      <div className="d-flex align-items-center justify-content-between mb-4 flex-wrap gap-2">
        <div>
          <h1 className="h3 fw-bold text-white mb-1">My Cart</h1>
          <p className="small tg-text-muted mb-0">
            {cartItems.length > 0 && restaurant
              ? `Ordering from ${restaurant.name} (${restaurant.city}) · Cart v${cart?.version ?? 1}`
              : "Your backend cart is synced with MongoDB Atlas"}
          </p>
        </div>

        {cartItems.length > 0 && (
          <ActionButton
            variant="glass"
            size="sm"
            disabled={cartLoading}
            onClick={clearCart}
          >
            <Trash2 size={15} />
            <span>Clear Cart</span>
          </ActionButton>
        )}
      </div>

      {cartLoading && !cart ? (
        <GlassCard className="p-4 text-center">
          <div className="spinner-border text-warning mb-2" role="status" />
          <div className="small tg-text-muted">Loading your cart...</div>
        </GlassCard>
      ) : cartItems.length === 0 ? (
        <GlassCard accent className="p-5 text-center">
          <div
            className="mx-auto mb-3 d-inline-flex align-items-center justify-content-center"
            style={{
              width: 72,
              height: 72,
              borderRadius: "50%",
              background: "rgba(124, 58, 237, 0.22)",
              border: "1px solid rgba(167, 139, 250, 0.35)",
            }}
          >
            <ShoppingBag size={32} color="#fbbf24" />
          </div>
          <h2 className="h4 fw-bold text-white mb-2">Your cart is empty</h2>
          <p className="small tg-text-muted mb-4">
            Browse restaurants or ask AI Genie to help add dishes.
          </p>
          <div className="d-flex justify-content-center gap-2 flex-wrap">
            <Link to="/home" className="tg-btn tg-btn--warm">
              Browse Restaurants
            </Link>
            <Link to="/ai-chat" className="tg-btn tg-btn--primary">
              Ask AI Genie
            </Link>
          </div>
        </GlassCard>
      ) : (
        <div className="row g-4">
          <div className="col-lg-8">
            <div className="d-flex flex-column gap-3">
              {cartItems.map((item) => {
                const visual = getFoodVisual({
                  cuisine: restaurant?.cuisine || "",
                  name: item.name,
                });
                const dietMark =
                  item.veg_type === "nonveg"
                    ? "nonveg"
                    : item.veg_type === "egg"
                      ? "egg"
                      : "veg";

                return (
                  <motion.div
                    layout
                    key={item.dish_id}
                    className="tg-glass-card p-3 d-flex align-items-center gap-3 flex-wrap flex-sm-nowrap"
                  >
                    <img src={visual} alt={item.name} className="tg-dish-square" />

                    <div className="flex-grow-1 min-w-0">
                      <div className="d-flex align-items-center gap-2 mb-1">
                        <span className={`tg-diet-mark tg-diet-mark--${dietMark}`} />
                        <h3 className="h6 fw-bold text-white mb-0 text-truncate">
                          {item.name}
                        </h3>
                        {item.jain_friendly && (
                          <span
                            className="tg-status-pill tg-status-pill--warn"
                            style={{ fontSize: "0.65rem" }}
                          >
                            Jain
                          </span>
                        )}
                      </div>
                      <div className="small tg-text-muted mb-1">
                        ₹{item.unit_price} per unit
                        {item.allergens?.length > 0
                          ? ` · Allergens: ${item.allergens.join(", ")}`
                          : ""}
                      </div>
                      <div className="fw-bold tg-text-lavender">
                        Item subtotal: ₹{item.item_subtotal}
                      </div>
                    </div>

                    <div className="d-flex align-items-center gap-2 ms-auto">
                      <div
                        className="d-inline-flex align-items-center gap-2 px-2 py-1 rounded-pill"
                        style={{
                          background: "rgba(11, 7, 25, 0.72)",
                          border: "1px solid rgba(167, 139, 250, 0.26)",
                        }}
                      >
                        <button
                          type="button"
                          className="tg-icon-btn"
                          style={{ width: 30, height: 30 }}
                          disabled={cartLoading}
                          onClick={() => updateCartItem(item.dish_id, item.quantity - 1)}
                          aria-label={`Decrease quantity of ${item.name}`}
                        >
                          <Minus size={14} />
                        </button>
                        <span className="fw-bold px-1 text-white">{item.quantity}</span>
                        <button
                          type="button"
                          className="tg-icon-btn"
                          style={{ width: 30, height: 30 }}
                          disabled={cartLoading || item.quantity >= 50}
                          onClick={() => updateCartItem(item.dish_id, item.quantity + 1)}
                          aria-label={`Increase quantity of ${item.name}`}
                        >
                          <Plus size={14} />
                        </button>
                      </div>

                      <button
                        type="button"
                        className="tg-icon-btn"
                        disabled={cartLoading}
                        onClick={() => removeCartItem(item.dish_id)}
                        aria-label={`Remove ${item.name}`}
                        title="Remove item"
                      >
                        <Trash2 size={16} color="#fda4af" />
                      </button>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </div>

          <div className="col-lg-4">
            <GlassCard accent className="p-4 sticky-lg-top" style={{ top: 88 }}>
              <h2 className="h5 fw-bold text-white mb-3">Server Bill Breakdown</h2>
              <div className="d-flex justify-content-between small tg-text-secondary mb-2">
                <span>Subtotal</span>
                <span className="fw-semibold text-white">₹{subtotal}</span>
              </div>
              <div className="d-flex justify-content-between small tg-text-secondary mb-2">
                <span>Delivery Fee</span>
                <span className="fw-semibold text-white">
                  {deliveryFee === 0 ? "FREE" : `₹${deliveryFee}`}
                </span>
              </div>
              {subtotal > 0 && subtotal < 500 && (
                <div className="small tg-text-lavender mb-3">
                  Add ₹{(500 - subtotal).toFixed(2)} more for free delivery (₹500 threshold).
                </div>
              )}

              <hr className="border-secondary border-opacity-25 my-3" />

              <div className="d-flex justify-content-between align-items-center mb-4">
                <span className="fw-bold text-white">Total Amount</span>
                <span className="h4 fw-bold mb-0 text-warning">₹{grandTotal}</span>
              </div>

              <ActionButton
                variant="warm"
                className="w-100"
                disabled={cartLoading}
                onClick={() => navigate("/order-preview")}
              >
                <span>Preview Order &amp; Guardrails</span>
                <ArrowRight size={17} />
              </ActionButton>
            </GlassCard>
          </div>
        </div>
      )}
    </MainLayout>
  );
}
