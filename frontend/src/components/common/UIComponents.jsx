import { Fragment } from "react";
import { motion } from "framer-motion";
import { X, CheckCircle2, AlertTriangle, Info } from "lucide-react";

function renderInlineMarkdown(text) {
  if (!text) return null;
  const nodes = [];
  const tokenRegex = /(\*\*[^*\n]+\*\*|__[^_\n]+__|`[^`\n]+`|\*[^*\n]+\*|_[^_\n]+_)/g;
  let lastIndex = 0;
  let match;
  let key = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(<Fragment key={`t-${key++}`}>{text.slice(lastIndex, match.index)}</Fragment>);
    }
    const token = match[0];
    if ((token.startsWith("**") && token.endsWith("**")) || (token.startsWith("__") && token.endsWith("__"))) {
      nodes.push(<strong key={`b-${key++}`}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code key={`c-${key++}`} className="tg-md-code">
          {token.slice(1, -1)}
        </code>
      );
    } else {
      nodes.push(<em key={`i-${key++}`}>{token.slice(1, -1)}</em>);
    }
    lastIndex = match.index + token.length;
  }

  if (lastIndex < text.length) {
    nodes.push(<Fragment key={`t-${key++}`}>{text.slice(lastIndex)}</Fragment>);
  }
  return nodes;
}

export function SafeMarkdown({ content }) {
  const source = typeof content === "string" ? content.replace(/\r\n/g, "\n") : "";
  if (!source.trim()) return null;

  const lines = source.split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const Tag = level === 1 ? "h3" : level === 2 ? "h4" : level === 3 ? "h5" : "h6";
      blocks.push(
        <Tag key={`h-${blocks.length}`} className="tg-md-heading">
          {renderInlineMarkdown(headingMatch[2])}
        </Tag>
      );
      i += 1;
      continue;
    }

    if (/^[-*+]\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*+]\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ul key={`ul-${blocks.length}`} className="tg-md-list">
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineMarkdown(item)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      blocks.push(
        <ol key={`ol-${blocks.length}`} className="tg-md-list tg-md-list--ordered">
          {items.map((item, idx) => (
            <li key={idx}>{renderInlineMarkdown(item)}</li>
          ))}
        </ol>
      );
      continue;
    }

    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^(#{1,4})\s+/.test(lines[i].trim()) &&
      !/^[-*+]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      paraLines.push(lines[i].trim());
      i += 1;
    }

    blocks.push(
      <p key={`p-${blocks.length}`} className="tg-md-paragraph">
        {paraLines.map((pLine, idx) => (
          <Fragment key={idx}>
            {idx > 0 && <br />}
            {renderInlineMarkdown(pLine)}
          </Fragment>
        ))}
      </p>
    );
  }

  return <div className="tg-markdown">{blocks}</div>;
}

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
