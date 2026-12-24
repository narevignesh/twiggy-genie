import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { motion } from "framer-motion";
import { AlertCircle, ArrowRight, Eye, EyeOff, Lock, Mail } from "lucide-react";
import { MinimalLayout } from "../layouts/MainLayout";
import { BrandLogo, GenieMascot } from "../components/common/BrandLogo";
import { ActionButton, GlassCard, ModalDialog } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";
import { normalizeApiError } from "../services/api";

export default function Login() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, showToast } = useApp();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;
    setServerError(null);

    const nextErrors = {};
    if (!email.trim() || !email.includes("@")) {
      nextErrors.email = "Enter a valid email address.";
    }
    if (!password || password.length < 1) {
      nextErrors.password = "Enter your password.";
    }
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSubmitting(true);
    try {
      const user = await login({ email: email.trim(), password });
      showToast("Welcome back", `Signed in as ${user.name}.`, "success");
      const target = location.state?.from || "/home";
      navigate(target, { replace: true });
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
        <div className="col-md-8 col-lg-5">
          <motion.div
            initial={{ opacity: 0, y: 18 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
          >
            <GlassCard accent className="p-4 p-sm-5">
              <div className="text-center mb-4">
                <div className="d-flex justify-content-center mb-2">
                  <GenieMascot size={92} />
                </div>
                <div className="d-flex justify-content-center mb-2">
                  <BrandLogo compact />
                </div>
                <h1 className="h3 fw-bold text-white mb-1">Welcome Back!</h1>
                <p className="small tg-text-muted mb-0">
                  Sign in with your Twiggy Genie account.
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
                <div className="mb-3">
                  <label htmlFor="login-email" className="form-label small fw-semibold tg-text-lavender">
                    Email Address
                  </label>
                  <div className="tg-input-wrap">
                    <Mail size={17} className="tg-input-icon" />
                    <input
                      id="login-email"
                      name="email"
                      type="email"
                      autoComplete="email"
                      className="tg-input tg-input--with-icon"
                      placeholder="you@example.com"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                    />
                  </div>
                  {errors.email && (
                    <div className="small text-danger mt-1">{errors.email}</div>
                  )}
                </div>

                <div className="mb-3">
                  <label htmlFor="login-password" className="form-label small fw-semibold tg-text-lavender">
                    Password
                  </label>
                  <div className="tg-input-wrap">
                    <Lock size={17} className="tg-input-icon" />
                    <input
                      id="login-password"
                      name="password"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      className="tg-input tg-input--with-icon pe-5"
                      placeholder="Enter your password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn btn-sm position-absolute end-0 me-2 border-0 text-secondary"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? "Hide password" : "Show password"}
                    >
                      {showPassword ? <EyeOff size={17} /> : <Eye size={17} />}
                    </button>
                  </div>
                  {errors.password && (
                    <div className="small text-danger mt-1">{errors.password}</div>
                  )}
                </div>

                <div className="d-flex justify-content-end mb-4 small">
                  <button
                    type="button"
                    className="btn btn-link btn-sm p-0 text-decoration-none tg-text-lavender"
                    onClick={() => setForgotOpen(true)}
                  >
                    Forgot password?
                  </button>
                </div>

                <ActionButton
                  type="submit"
                  variant="primary"
                  className="w-100 mb-3"
                  disabled={submitting}
                >
                  <span>{submitting ? "Signing In..." : "Sign In"}</span>
                  <ArrowRight size={17} />
                </ActionButton>
              </form>

              <div className="text-center small tg-text-muted">
                Don&apos;t have an account?{" "}
                <Link to="/register" className="fw-bold tg-text-lavender">
                  Create Account
                </Link>
              </div>
            </GlassCard>
          </motion.div>
        </div>
      </div>

      <ModalDialog
        isOpen={forgotOpen}
        onClose={() => setForgotOpen(false)}
        title="Password Reset Unavailable"
      >
        <p className="small tg-text-secondary mb-3">
          Self-service password reset is not supported by the current backend API
          (`/api/auth/register` and `/api/auth/login` only). Register a new account if needed.
        </p>
        <div className="d-flex justify-content-end">
          <ActionButton variant="glass" size="sm" onClick={() => setForgotOpen(false)}>
            Close
          </ActionButton>
        </div>
      </ModalDialog>
    </MinimalLayout>
  );
}
