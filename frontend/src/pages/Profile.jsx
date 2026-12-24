import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ChevronRight,
  Crown,
  Edit3,
  HeartPulse,
  LogOut,
  MapPin,
  ReceiptText,
  ShieldAlert,
  Sparkles,
  Trash2,
} from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { ActionButton, GlassCard, ModalDialog } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { listOrders } from "../services/orderService";
import { clearMemory, getMemory } from "../services/memoryService";
import { normalizeApiError } from "../services/api";

export default function Profile() {
  const navigate = useNavigate();
  const { user, profile, saveProfilePatch, logout, showToast } = useApp();

  const [editOpen, setEditOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [orderCount, setOrderCount] = useState(null);
  const [memory, setMemory] = useState(null);
  const [clearingMemory, setClearingMemory] = useState(false);
  const [draft, setDraft] = useState({
    diet: profile?.diet || "veg",
    allergens: (profile?.allergens || []).join(", "),
    budget: profile?.budget ?? "",
    city: profile?.city || "",
    deliveryAddress: profile?.delivery_address || "",
  });

  useEffect(() => {
    setDraft({
      diet: profile?.diet || "veg",
      allergens: (profile?.allergens || []).join(", "),
      budget: profile?.budget ?? "",
      city: profile?.city || "",
      deliveryAddress: profile?.delivery_address || "",
    });
  }, [profile]);

  useEffect(() => {
    let active = true;
    listOrders({ page: 1, page_size: 1 })
      .then((res) => {
        if (active) setOrderCount(res.total ?? 0);
      })
      .catch(() => {});
    getMemory()
      .then((mem) => {
        if (active) setMemory(mem);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const handleClearMemory = async () => {
    if (clearingMemory) return;
    setClearingMemory(true);
    try {
      const reset = await clearMemory();
      setMemory(reset);
      showToast("Memory Cleared", "AI learned preferences have been reset.", "info");
    } catch (err) {
      showToast("Reset Failed", normalizeApiError(err).message, "warn");
    } finally {
      setClearingMemory(false);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (saving) return;

    const cleanedAllergens = draft.allergens
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);

    const payload = {
      diet: draft.diet,
      allergens: cleanedAllergens,
      city: draft.city.trim() || null,
      delivery_address: draft.deliveryAddress.trim() || null,
    };
    if (draft.budget !== "" && Number(draft.budget) > 0) {
      payload.budget = Number(draft.budget);
    }

    setSaving(true);
    try {
      await saveProfilePatch(payload);
      setEditOpen(false);
      showToast("Profile Updated", "Dietary and delivery preferences saved.", "success");
    } catch (err) {
      showToast("Update Failed", normalizeApiError(err).message, "warn");
    } finally {
      setSaving(false);
    }
  };

  const handleLogout = () => {
    logout();
    navigate("/login", { replace: true });
  };

  return (
    <MainLayout>
      <div className="row g-4">
        <div className="col-lg-5">
          <GlassCard accent className="p-4 text-center h-100">
            <div className="position-relative d-inline-block mb-3">
              <div
                style={{
                  width: 88,
                  height: 88,
                  borderRadius: "50%",
                  background: "var(--tg-grad-primary)",
                  display: "grid",
                  placeItems: "center",
                  fontSize: "2rem",
                  fontWeight: 800,
                  color: "#fff",
                  boxShadow: "var(--tg-shadow-glow-purple)",
                }}
              >
                {(user?.name || "U").slice(0, 1).toUpperCase()}
              </div>
              <span
                className="position-absolute top-0 end-0 p-1 rounded-circle"
                style={{ background: "rgba(11,7,25,0.9)", border: "1px solid #fbbf24" }}
                title="Verified Account"
              >
                <Crown size={15} color="#fbbf24" />
              </span>
            </div>

            <h1 className="h4 fw-bold text-white mb-1">{user?.name}</h1>
            <div className="small tg-text-muted mb-3">{user?.email}</div>

            <div className="d-flex justify-content-center gap-2 flex-wrap mb-4">
              <span className="tg-status-pill tg-status-pill--open">
                Diet: {(profile?.diet || "veg").toUpperCase()}
              </span>
              <span className="tg-status-pill tg-status-pill--warn">
                {profile?.budget ? `Budget: ₹${profile.budget}` : "No Budget Cap"}
              </span>
            </div>

            <ActionButton
              variant="primary"
              size="sm"
              className="w-100"
              onClick={() => setEditOpen(true)}
            >
              <Edit3 size={15} />
              <span>Edit Preferences</span>
            </ActionButton>
          </GlassCard>
        </div>

        <div className="col-lg-7">
          <GlassCard className="p-4 mb-3">
            <h2 className="h6 fw-bold tg-text-lavender mb-3">Backend Guardrails &amp; Account</h2>

            <div className="d-flex flex-column gap-3">
              <div className="d-flex align-items-center justify-content-between">
                <div className="d-flex align-items-center gap-3">
                  <HeartPulse size={19} color="#34d399" />
                  <div>
                    <div className="fw-semibold text-white">Dietary Preference</div>
                    <div className="small tg-text-muted">Enforced by preview &amp; AI agent</div>
                  </div>
                </div>
                <span className="tg-status-pill tg-status-pill--open">
                  {(profile?.diet || "veg").toUpperCase()}
                </span>
              </div>

              <div className="d-flex align-items-center justify-content-between">
                <div className="d-flex align-items-center gap-3">
                  <ShieldAlert size={19} color="#fbbf24" />
                  <div>
                    <div className="fw-semibold text-white">Allergies</div>
                    <div className="small tg-text-muted">Conservative allergen exclusion</div>
                  </div>
                </div>
                <span className="small tg-text-lavender fw-semibold">
                  {profile?.allergens?.length ? profile.allergens.join(", ") : "None"}
                </span>
              </div>

              <Link
                to="/orders"
                className="d-flex align-items-center justify-content-between text-decoration-none"
              >
                <div className="d-flex align-items-center gap-3">
                  <ReceiptText size={19} color="#a78bfa" />
                  <div>
                    <div className="fw-semibold text-white">Order History</div>
                    <div className="small tg-text-muted">
                      {orderCount !== null
                        ? `${orderCount} persisted order${orderCount === 1 ? "" : "s"}`
                        : "View your real orders"}
                    </div>
                  </div>
                </div>
                <ChevronRight size={18} color="#8b85ad" />
              </Link>

              <div className="d-flex align-items-start gap-3">
                <MapPin size={19} color="#ec4899" className="mt-1" />
                <div>
                  <div className="fw-semibold text-white">Saved City &amp; Delivery Address</div>
                  <div className="small tg-text-muted">
                    {profile?.city || "City unset"}
                    {profile?.delivery_address ? ` · ${profile.delivery_address}` : ""}
                  </div>
                </div>
              </div>
            </div>
          </GlassCard>

          <GlassCard className="p-4 mb-3">
            <div className="d-flex justify-content-between align-items-center mb-2 gap-2">
              <h2 className="h6 fw-bold tg-text-lavender mb-0 d-flex align-items-center gap-2">
                <Sparkles size={16} color="#a78bfa" />
                <span>AI Preference Memory</span>
              </h2>
              <button
                type="button"
                className="tg-btn tg-btn--glass tg-btn--sm"
                disabled={clearingMemory}
                onClick={handleClearMemory}
              >
                <Trash2 size={13} color="#fda4af" />
                <span>{clearingMemory ? "Clearing..." : "Clear Memory"}</span>
              </button>
            </div>
            <p className="small tg-text-muted mb-3">
              Advisory taste memory learned from past orders &amp; chat (never overrides dietary or allergen rules).
            </p>
            <div className="d-flex flex-column gap-2 small">
              <div>
                <span className="tg-text-muted">Favorite Cuisines: </span>
                <span className="text-white">
                  {memory?.favorite_cuisines?.length ? memory.favorite_cuisines.join(", ") : "None yet"}
                </span>
              </div>
              <div>
                <span className="tg-text-muted">Preferred Spice Max: </span>
                <span className="text-white">
                  {memory?.preferred_spice_max ? `${memory.preferred_spice_max}/5` : "Not learned yet"}
                </span>
              </div>
              <div>
                <span className="tg-text-muted">Favorite Dishes: </span>
                <span className="text-white">
                  {memory?.favorite_dishes?.length ? memory.favorite_dishes.slice(0, 4).join(", ") : "None yet"}
                </span>
              </div>
              {memory?.custom_notes?.length > 0 && (
                <div>
                  <span className="tg-text-muted">Notes: </span>
                  <span className="tg-text-lavender">{memory.custom_notes.join(" · ")}</span>
                </div>
              )}
            </div>
          </GlassCard>

          <ActionButton variant="glass" className="w-100" onClick={handleLogout}>
            <LogOut size={17} color="#fda4af" />
            <span style={{ color: "#fda4af" }}>Logout</span>
          </ActionButton>
        </div>
      </div>

      <ModalDialog
        isOpen={editOpen}
        onClose={() => setEditOpen(false)}
        title="Update Dietary & Delivery Profile"
      >
        <form onSubmit={handleSave} className="d-flex flex-column gap-3">
          <div>
            <label htmlFor="profile-diet" className="form-label small tg-text-lavender">
              Dietary Preference
            </label>
            <select
              id="profile-diet"
              name="diet"
              className="tg-input"
              value={draft.diet}
              onChange={(e) => setDraft({ ...draft, diet: e.target.value })}
            >
              <option value="veg">Veg</option>
              <option value="jain">Jain</option>
              <option value="egg">Egg</option>
              <option value="nonveg">Non-Veg</option>
            </select>
          </div>
          <div>
            <label htmlFor="profile-allergens" className="form-label small tg-text-lavender">
              Allergens (comma-separated)
            </label>
            <input
              id="profile-allergens"
              name="allergens"
              type="text"
              className="tg-input"
              placeholder="peanut, dairy, shellfish"
              value={draft.allergens}
              onChange={(e) => setDraft({ ...draft, allergens: e.target.value })}
            />
          </div>
          <div>
            <label htmlFor="profile-budget" className="form-label small tg-text-lavender">
              Budget Ceiling (₹)
            </label>
            <input
              id="profile-budget"
              name="budget"
              type="number"
              min="1"
              className="tg-input"
              placeholder="Leave blank if unset"
              value={draft.budget}
              onChange={(e) => setDraft({ ...draft, budget: e.target.value })}
            />
          </div>
          <div>
            <label htmlFor="profile-city" className="form-label small tg-text-lavender">
              City
            </label>
            <input
              id="profile-city"
              name="city"
              type="text"
              autoComplete="address-level2"
              className="tg-input"
              value={draft.city}
              onChange={(e) => setDraft({ ...draft, city: e.target.value })}
            />
          </div>
          <div>
            <label htmlFor="profile-address" className="form-label small tg-text-lavender">
              Delivery Address
            </label>
            <input
              id="profile-address"
              name="deliveryAddress"
              type="text"
              autoComplete="street-address"
              className="tg-input"
              value={draft.deliveryAddress}
              onChange={(e) => setDraft({ ...draft, deliveryAddress: e.target.value })}
            />
          </div>
          <div className="d-flex justify-content-end gap-2 mt-2">
            <ActionButton type="button" variant="glass" size="sm" onClick={() => setEditOpen(false)}>
              Cancel
            </ActionButton>
            <ActionButton type="submit" variant="warm" size="sm" disabled={saving}>
              {saving ? "Saving..." : "Save Profile"}
            </ActionButton>
          </div>
        </form>
      </ModalDialog>
    </MainLayout>
  );
}
