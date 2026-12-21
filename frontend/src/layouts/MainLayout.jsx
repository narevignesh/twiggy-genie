import { motion } from "framer-motion";
import { Navbar, MobileBottomNav } from "../components/layout/Navigation";
import { ToastStack } from "../components/common/UIComponents";
import { useApp } from "../context/AppContext";

export function MainLayout({ children }) {
  const { toasts, dismissToast } = useApp();

  return (
    <div className="tg-app-shell">
      <div className="tg-backdrop-orbs" aria-hidden="true">
        <div className="tg-orb tg-orb--purple" />
        <div className="tg-orb tg-orb--orange" />
        <div className="tg-orb tg-orb--pink" />
      </div>

      <Navbar />

      <main className="tg-page-main">
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28 }}
          className="tg-container"
        >
          {children}
        </motion.div>
      </main>

      <MobileBottomNav />
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export function MinimalLayout({ children }) {
  const { toasts, dismissToast } = useApp();

  return (
    <div className="tg-app-shell">
      <div className="tg-backdrop-orbs" aria-hidden="true">
        <div className="tg-orb tg-orb--purple" />
        <div className="tg-orb tg-orb--orange" />
        <div className="tg-orb tg-orb--pink" />
      </div>
      <main className="tg-page-main d-flex align-items-center justify-content-center py-4">
        <div className="tg-container">{children}</div>
      </main>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}
