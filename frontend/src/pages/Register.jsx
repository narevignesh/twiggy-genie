import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { AlertCircle, ArrowRight, Eye, EyeOff, Lock, Mail, User } from "lucide-react";
import { MinimalLayout } from "../layouts/MainLayout";
import { BrandLogo, GenieMascot } from "../components/common/BrandLogo";
import { ActionButton, GlassCard } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { normalizeApiError } from "../services/api";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export default function Register() {
  const navigate = useNavigate();
  const { register, showToast } = useApp();
  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    confirmPassword: "",
    city: "Bengaluru",
    diet: "veg",
    allergensText: "",
    budget: "",
    deliveryAddress: "",
    acceptedTerms: false,
  });
  const [showPass, setShowPass] = useState(false);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const updateField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setServerError(null);

    const next = {};
    if (form.name.trim().length < 2) {
      next.name = "Full name must be at least 2 characters.";
    }
    if (!form.email.trim() || !form.email.includes("@")) {
      next.email = "Enter a valid email address.";
    }
    if (form.password.length < 8) {
      next.password = "Password must be at least 8 characters.";
    }
    if (form.confirmPassword !== form.password) {
      next.confirmPassword = "Passwords do not match.";
    }
    if (form.budget && Number(form.budget) <= 0) {
      next.budget = "Budget must be positive.";
    }
    if (!form.acceptedTerms) {
      next.acceptedTerms = "Please accept the Terms & Conditions.";
    }
    setErrors(next);
    if (Object.keys(next).length > 0) return;

    const allergens = form.allergensText
      .split(",")
      .map((item) => item.trim().toLowerCase())
      .filter(Boolean);

    const payload = {
      name: form.name.trim(),
      email: form.email.trim(),
      password: form.password,
      city: form.city || null,
      delivery_address: form.deliveryAddress.trim() || null,
      diet: form.diet,
      allergens,
      budget: form.budget ? Number(form.budget) : null,
    };

    setSubmitting(true);
    try {
      const user = await register(payload);
      showToast("Account created", `Welcome to Twiggy Genie, ${user.name}!`, "success");
      navigate("/home", { replace: true });
    } catch (err) {
      const normalized = normalizeApiError(err);
      setServerError(normalized.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <MinimalLayout>
      <div className="row justify-content-center">
        <div className="col-md-9 col-lg-6">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
          >
            <GlassCard accent className="p-4 p-sm-5">
              <div className="text-center mb-4">
                <div className="d-flex justify-content-center mb-2">
                  <GenieMascot size={80} />
                </div>
                <div className="d-flex justify-content-center mb-2">
                  <BrandLogo compact />
                </div>
                <h1 className="h3 fw-bold text-white mb-1">Create Your Account</h1>
                <p className="small tg-text-muted mb-0">
                  Set your diet, allergen exclusions, and delivery preferences.
                </p>
              </div>

              {serverError && (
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
                  <span>{serverError}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} noValidate>
                <div className="row g-3">
                  <div className="col-sm-6">
                    <label htmlFor="reg-name" className="form-label small fw-semibold tg-text-lavender">
                      Full Name
                    </label>
                    <div className="tg-input-wrap">
                      <User size={17} className="tg-input-icon" />
                      <input
                        id="reg-name"
                        name="name"
                        type="text"
                        autoComplete="name"
                        className="tg-input tg-input--with-icon"
                        placeholder="Nare Vignesh"
                        value={form.name}
                        onChange={(e) => updateField("name", e.target.value)}
                      />
                    </div>
                    {errors.name && <div className="small text-danger mt-1">{errors.name}</div>}
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-email" className="form-label small fw-semibold tg-text-lavender">
                      Email Address
                    </label>
                    <div className="tg-input-wrap">
                      <Mail size={17} className="tg-input-icon" />
                      <input
                        id="reg-email"
                        name="email"
                        type="email"
                        autoComplete="email"
                        className="tg-input tg-input--with-icon"
                        placeholder="you@example.com"
                        value={form.email}
                        onChange={(e) => updateField("email", e.target.value)}
                      />
                    </div>
                    {errors.email && <div className="small text-danger mt-1">{errors.email}</div>}
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-pass" className="form-label small fw-semibold tg-text-lavender">
                      Password
                    </label>
                    <div className="tg-input-wrap">
                      <Lock size={17} className="tg-input-icon" />
                      <input
                        id="reg-pass"
                        name="password"
                        type={showPass ? "text" : "password"}
                        autoComplete="new-password"
                        className="tg-input tg-input--with-icon pe-5"
                        placeholder="Min 8 characters"
                        value={form.password}
                        onChange={(e) => updateField("password", e.target.value)}
                      />
                      <button
                        type="button"
                        className="btn btn-sm position-absolute end-0 me-2 border-0 text-secondary"
                        onClick={() => setShowPass((p) => !p)}
                        aria-label={showPass ? "Hide password" : "Show password"}
                      >
                        {showPass ? <EyeOff size={17} /> : <Eye size={17} />}
                      </button>
                    </div>
                    {errors.password && <div className="small text-danger mt-1">{errors.password}</div>}
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-confirm" className="form-label small fw-semibold tg-text-lavender">
                      Confirm Password
                    </label>
                    <div className="tg-input-wrap">
                      <Lock size={17} className="tg-input-icon" />
                      <input
                        id="reg-confirm"
                        name="confirmPassword"
                        type={showPass ? "text" : "password"}
                        autoComplete="new-password"
                        className="tg-input tg-input--with-icon"
                        placeholder="Re-enter password"
                        value={form.confirmPassword}
                        onChange={(e) => updateField("confirmPassword", e.target.value)}
                      />
                    </div>
                    {errors.confirmPassword && (
                      <div className="small text-danger mt-1">{errors.confirmPassword}</div>
                    )}
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-city" className="form-label small fw-semibold tg-text-lavender">
                      City
                    </label>
                    <select
                      id="reg-city"
                      name="city"
                      autoComplete="address-level2"
                      className="tg-input"
                      value={form.city}
                      onChange={(e) => updateField("city", e.target.value)}
                    >
                      {CITIES.map((city) => (
                        <option key={city} value={city}>
                          {city}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-diet" className="form-label small fw-semibold tg-text-lavender">
                      Dietary Preference
                    </label>
                    <select
                      id="reg-diet"
                      name="diet"
                      className="tg-input"
                      value={form.diet}
                      onChange={(e) => updateField("diet", e.target.value)}
                    >
                      <option value="veg">Veg</option>
                      <option value="jain">Jain</option>
                      <option value="egg">Egg</option>
                      <option value="nonveg">Non-Veg</option>
                    </select>
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-allergens" className="form-label small fw-semibold tg-text-lavender">
                      Allergens (comma-separated)
                    </label>
                    <input
                      id="reg-allergens"
                      name="allergens"
                      type="text"
                      className="tg-input"
                      placeholder="e.g. peanut, dairy"
                      value={form.allergensText}
                      onChange={(e) => updateField("allergensText", e.target.value)}
                    />
                  </div>

                  <div className="col-sm-6">
                    <label htmlFor="reg-budget" className="form-label small fw-semibold tg-text-lavender">
                      Optional Budget Cap (₹)
                    </label>
                    <input
                      id="reg-budget"
                      name="budget"
                      type="number"
                      min="1"
                      className="tg-input"
                      placeholder="e.g. 500"
                      value={form.budget}
                      onChange={(e) => updateField("budget", e.target.value)}
                    />
                    {errors.budget && <div className="small text-danger mt-1">{errors.budget}</div>}
                  </div>

                  <div className="col-12">
                    <label htmlFor="reg-address" className="form-label small fw-semibold tg-text-lavender">
                      Delivery Address (optional)
                    </label>
                    <input
                      id="reg-address"
                      name="deliveryAddress"
                      type="text"
                      autoComplete="street-address"
                      className="tg-input"
                      placeholder="100 Feet Road, Indiranagar"
                      value={form.deliveryAddress}
                      onChange={(e) => updateField("deliveryAddress", e.target.value)}
                    />
                  </div>
                </div>

                <div className="my-4">
                  <label htmlFor="reg-terms" className="d-inline-flex align-items-start gap-2 small text-secondary">
                    <input
                      id="reg-terms"
                      name="acceptedTerms"
                      type="checkbox"
                      className="form-check-input mt-1"
                      checked={form.acceptedTerms}
                      onChange={(e) => updateField("acceptedTerms", e.target.checked)}
                    />
                    <span>
                      I agree to the <span className="tg-text-lavender">Terms &amp; Conditions</span>{" "}
                      and dietary guardrail enforcement.
                    </span>
                  </label>
                  {errors.acceptedTerms && (
                    <div className="small text-danger mt-1">{errors.acceptedTerms}</div>
                  )}
                </div>

                <ActionButton
                  type="submit"
                  variant="warm"
                  className="w-100 mb-3"
                  disabled={submitting}
                >
                  <span>{submitting ? "Creating Account..." : "Create Account"}</span>
                  <ArrowRight size={17} />
                </ActionButton>
              </form>

              <div className="text-center small tg-text-muted">
                Already have an account?{" "}
                <Link to="/login" className="fw-bold tg-text-lavender">
                  Sign In
                </Link>
              </div>
            </GlassCard>
          </motion.div>
        </div>
      </div>
    </MinimalLayout>
  );
}
