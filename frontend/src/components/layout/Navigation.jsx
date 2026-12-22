import { Link, NavLink } from "react-router-dom";
import {
  Bot,
  Home,
  Moon,
  ReceiptText,
  ShoppingBag,
  Sun,
  User,
  UtensilsCrossed,
} from "lucide-react";
import { BrandLogo } from "../common/BrandLogo";
import { useApp } from "../../context/AppContext";

const NAV_ITEMS = [
  { to: "/home", label: "Home", icon: Home },
  { to: "/menu", label: "Menu", icon: UtensilsCrossed },
  { to: "/ai-chat", label: "AI Genie", icon: Bot },
  { to: "/orders", label: "Orders", icon: ReceiptText },
  { to: "/profile", label: "Profile", icon: User },
];

export function Navbar() {
  const { totalCount, user, isAuthenticated, theme, toggleTheme } = useApp();

  return (
    <header className="tg-navbar">
      <div className="tg-container tg-navbar-inner">
        <Link to={isAuthenticated ? "/home" : "/"} aria-label="Twiggy Genie home">
          <BrandLogo />
        </Link>

        <nav className="tg-nav-links" aria-label="Primary navigation">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `tg-nav-pill ${isActive ? "active" : ""}`
              }
            >
              <Icon size={16} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="d-flex align-items-center gap-2">
          <button
            type="button"
            className="tg-icon-btn"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
            title={theme === "dark" ? "Light mode" : "Dark mode"}
          >
            {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
          </button>
          {user?.name && (
            <Link
              to="/profile"
              className="d-none d-md-inline-flex tg-status-pill tg-status-pill--info"
              title={user.email}
            >
              {user.name}
            </Link>
          )}
          <Link
            to="/cart"
            className="tg-btn tg-btn--glass tg-btn--sm position-relative"
            aria-label="Open Cart"
          >
            <ShoppingBag size={16} />
            <span className="d-none d-sm-inline">Cart</span>
            <span
              className="badge rounded-pill"
              style={{
                background: "var(--tg-grad-cta-warm)",
                color: "#160a02",
                fontWeight: 800,
              }}
            >
              {totalCount}
            </span>
          </Link>
        </div>
      </div>
    </header>
  );
}

export function MobileBottomNav() {
  const { totalCount } = useApp();

  return (
    <nav className="tg-mobile-nav" aria-label="Mobile bottom navigation">
      <NavLink
        to="/home"
        className={({ isActive }) => `tg-mobile-nav-item ${isActive ? "active" : ""}`}
      >
        <Home size={18} />
        <span>Home</span>
      </NavLink>
      <NavLink
        to="/ai-chat"
        className={({ isActive }) => `tg-mobile-nav-item ${isActive ? "active" : ""}`}
      >
        <Bot size={18} />
        <span>Genie</span>
      </NavLink>
      <NavLink
        to="/cart"
        className={({ isActive }) => `tg-mobile-nav-item ${isActive ? "active" : ""}`}
        aria-label="Cart"
      >
        <div className="tg-mobile-cart-fab position-relative">
          <ShoppingBag size={19} />
          {totalCount > 0 && (
            <span
              style={{
                position: "absolute",
                top: -4,
                right: -4,
                background: "#f97316",
                color: "#160a02",
                fontSize: "0.65rem",
                fontWeight: 800,
                borderRadius: "9999px",
                padding: "1px 5px",
              }}
            >
              {totalCount}
            </span>
          )}
        </div>
        <span>Cart</span>
      </NavLink>
      <NavLink
        to="/orders"
        className={({ isActive }) => `tg-mobile-nav-item ${isActive ? "active" : ""}`}
      >
        <ReceiptText size={18} />
        <span>Orders</span>
      </NavLink>
      <NavLink
        to="/profile"
        className={({ isActive }) => `tg-mobile-nav-item ${isActive ? "active" : ""}`}
      >
        <User size={18} />
        <span>Profile</span>
      </NavLink>
    </nav>
  );
}
