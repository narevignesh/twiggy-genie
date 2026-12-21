import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import {
  ArrowRight,
  Bot,
  ShieldCheck,
  Sparkles,
  Truck,
  UtensilsCrossed,
} from "lucide-react";
import { BrandLogo, GenieMascot } from "../components/common/BrandLogo";
import { GlassCard } from "../components/common/UIComponents";
import { CUISINE_CATEGORIES, HERO_BANNER_IMAGE } from "../assets/dishVisuals";
import { useApp } from "../context/AppContext";

const HIGHLIGHTS = [
  {
    icon: Bot,
    title: "AI-Powered Ordering Buddy",
    desc: "Natural-language cravings translated safely via native Gemini function calling.",
  },
  {
    icon: ShieldCheck,
    title: "Smart Dietary Guardrails",
    desc: "Enforces Veg, Jain, allergen exclusions, budget caps & explicit > ₹2,000 confirmation.",
  },
  {
    icon: Truck,
    title: "MCP Tool Architecture",
    desc: "Backed by 8 verified Streamable HTTP MCP tools and live ETA calculations.",
  },
];

export default function Welcome() {
  const { isAuthenticated, user } = useApp();

  return (
    <div className="tg-app-shell">
      <div className="tg-backdrop-orbs" aria-hidden="true">
        <div className="tg-orb tg-orb--purple" />
        <div className="tg-orb tg-orb--orange" />
        <div className="tg-orb tg-orb--pink" />
      </div>

      <header className="tg-navbar">
        <div className="tg-container tg-navbar-inner">
          <BrandLogo />
          <div className="d-flex align-items-center gap-2">
            {isAuthenticated ? (
              <>
                <span className="small tg-text-lavender d-none d-sm-inline">
                  Signed in as {user?.name}
                </span>
                <Link to="/home" className="tg-btn tg-btn--primary tg-btn--sm">
                  Open App
                </Link>
              </>
            ) : (
              <>
                <Link to="/login" className="tg-btn tg-btn--glass tg-btn--sm">
                  Login
                </Link>
                <Link to="/register" className="tg-btn tg-btn--primary tg-btn--sm">
                  Register
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="tg-page-main py-4 py-lg-5">
        <div className="tg-container">
          <GlassCard accent className="p-4 p-md-5 overflow-hidden mb-4">
            <div className="row align-items-center g-4">
              <div className="col-lg-7">
                <motion.div
                  initial={{ opacity: 0, y: 18 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4 }}
                >
                  <span className="tg-status-pill tg-status-pill--info mb-3">
                    <Sparkles size={14} />
                    Your AI Food Ordering Buddy
                  </span>

                  <h1 className="display-4 fw-bold lh-sm mb-3">
                    <span className="tg-text-gradient">Crave it. Ask it.</span>{" "}
                    <span className="text-white">Get it!</span>
                  </h1>

                  <p className="lead tg-text-secondary mb-4" style={{ maxWidth: 560 }}>
                    Discover 120 restaurants and 3,000 dishes across 6 Indian cities, filter
                    effortlessly for Veg, Jain & allergy-safe meals, and preview every rupee before you order.
                  </p>

                  <div className="d-flex flex-wrap gap-3 align-items-center">
                    <Link
                      to={isAuthenticated ? "/home" : "/login"}
                      className="tg-btn tg-btn--warm tg-anim-glow"
                    >
                      <UtensilsCrossed size={18} />
                      <span>{isAuthenticated ? "Explore Restaurants" : "Sign In to Order"}</span>
                      <ArrowRight size={18} />
                    </Link>

                    <Link
                      to={isAuthenticated ? "/ai-chat" : "/register"}
                      className="tg-btn tg-btn--primary"
                    >
                      <Bot size={18} />
                      <span>{isAuthenticated ? "Open AI Genie Chat" : "Create Account"}</span>
                    </Link>
                  </div>
                </motion.div>
              </div>

              <div className="col-lg-5 text-center position-relative">
                <GenieMascot size={240} />

                <motion.div
                  animate={{ y: [0, -8, 0] }}
                  transition={{ duration: 3.6, repeat: Infinity, ease: "easeInOut" }}
                  className="tg-glass-card p-2 d-inline-flex align-items-center gap-2 mt-2"
                  style={{ borderRadius: 18 }}
                >
                  <img
                    src={CUISINE_CATEGORIES[3].image}
                    alt="Pizza"
                    style={{ width: 44, height: 44, borderRadius: 12, objectFit: "cover" }}
                  />
                  <div className="text-start pe-2">
                    <div className="small fw-bold text-white">120 Kitchens · 6 Cities</div>
                    <div className="small tg-text-lavender" style={{ fontSize: "0.75rem" }}>
                      Live Atlas Dataset
                    </div>
                  </div>
                </motion.div>

                <motion.div
                  animate={{ y: [0, 7, 0] }}
                  transition={{ duration: 4.1, repeat: Infinity, ease: "easeInOut" }}
                  className="tg-glass-card p-2 d-none d-sm-inline-flex align-items-center gap-2 ms-2 mt-2"
                  style={{ borderRadius: 18 }}
                >
                  <img
                    src={HERO_BANNER_IMAGE}
                    alt="Gourmet burger"
                    style={{ width: 44, height: 44, borderRadius: 12, objectFit: "cover" }}
                  />
                  <div className="text-start pe-2">
                    <div className="small fw-bold text-white">Allergy-Safe Picks</div>
                    <div className="small text-success" style={{ fontSize: "0.75rem" }}>
                      Verified by Guardrails
                    </div>
                  </div>
                </motion.div>
              </div>
            </div>
          </GlassCard>

          <div className="row g-3">
            {HIGHLIGHTS.map((item, idx) => {
              const Icon = item.icon;
              return (
                <div className="col-md-4" key={item.title}>
                  <motion.div
                    initial={{ opacity: 0, y: 14 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.1 + idx * 0.08 }}
                    className="tg-glass-card tg-glass-card--interactive p-4 h-100"
                  >
                    <div
                      className="mb-3 d-inline-flex align-items-center justify-content-center"
                      style={{
                        width: 46,
                        height: 46,
                        borderRadius: 14,
                        background: "rgba(124, 58, 237, 0.22)",
                        border: "1px solid rgba(167, 139, 250, 0.35)",
                      }}
                    >
                      <Icon size={22} color="#fbbf24" />
                    </div>
                    <h2 className="h5 fw-bold text-white mb-2">{item.title}</h2>
                    <p className="small tg-text-muted mb-0">{item.desc}</p>
                  </motion.div>
                </div>
              );
            })}
          </div>
        </div>
      </main>
    </div>
  );
}
