import { motion } from "framer-motion";
import { X, CheckCircle2, AlertTriangle, Info } from "lucide-react";

export function GlassCard({
  children,
  className = "",
  interactive = false,
  accent = false,
  style,
}) {
  const classes = [
    "tg-glass-card",
    interactive ? "tg-glass-card--interactive" : "",
    accent ? "tg-glass-card--accent" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} style={style}>
      {children}
    </div>
  );
}

export function ActionButton({
  children,
  variant = "primary",
  size = "md",
  className = "",
  ...props
}) {
  const classes = [
    "tg-btn",
    `tg-btn--${variant}`,
    size === "sm" ? "tg-btn--sm" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <motion.button
      whileTap={{ scale: 0.97 }}
      className={classes}
      {...props}
    >
      {children}
    </motion.button>
  );
}

export function ModalDialog({ isOpen, onClose, title, children }) {
  if (!isOpen) return null;

  return (
    <div className="tg-modal-backdrop" role="dialog" aria-modal="true" onClick={onClose}>
      <motion.div
        initial={{ opacity: 0, scale: 0.94, y: 12 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.94, y: 12 }}
        transition={{ duration: 0.2 }}
        className="tg-glass-card tg-modal-panel p-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="d-flex align-items-center justify-content-between mb-3">
          <h3 className="h5 mb-0 fw-bold">{title}</h3>
          <button type="button" className="tg-icon-btn" onClick={onClose} aria-label="Close modal">
            <X size={18} />
          </button>
        </div>
        {children}
      </motion.div>
    </div>
  );
}

export function ToastStack({ toasts, onDismiss }) {
  if (!toasts.length) return null;

  const iconForTone = (tone) => {
    if (tone === "success") return <CheckCircle2 size={18} color="#34d399" />;
    if (tone === "warn") return <AlertTriangle size={18} color="#fbbf24" />;
    return <Info size={18} color="#c4b5fd" />;
  };

  return (
    <div className="tg-toast-stack" aria-live="polite">
      {toasts.map((toast) => (
        <motion.div
          key={toast.id}
          initial={{ opacity: 0, x: 24 }}
          animate={{ opacity: 1, x: 0 }}
          className="tg-toast"
        >
          <div className="mt-1">{iconForTone(toast.tone)}</div>
          <div className="flex-grow-1 small">
            <div className="fw-bold">{toast.title}</div>
            <div className="tg-text-muted">{toast.message}</div>
          </div>
          <button
            type="button"
            className="btn btn-sm p-0 text-secondary border-0"
            onClick={() => onDismiss(toast.id)}
            aria-label="Dismiss notification"
          >
            <X size={15} />
          </button>
        </motion.div>
      ))}
    </div>
  );
}

export function RestaurantGridSkeleton({ count = 3 }) {
  return (
    <div className="tg-grid-restaurants">
      {Array.from({ length: count }).map((_, idx) => (
        <div key={idx} className="tg-glass-card p-3">
          <div className="tg-skeleton mb-3" style={{ height: 170 }} />
          <div className="tg-skeleton mb-2" style={{ height: 20, width: "68%" }} />
          <div className="tg-skeleton" style={{ height: 15, width: "45%" }} />
        </div>
      ))}
    </div>
  );
}
