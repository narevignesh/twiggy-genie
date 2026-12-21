import { motion } from "framer-motion";

export function BrandLogo({ compact = false }) {
  return (
    <div className="d-inline-flex align-items-center gap-2">
      <div
        style={{
          width: compact ? 36 : 42,
          height: compact ? 36 : 42,
          borderRadius: 14,
          background: "linear-gradient(135deg, #7c3aed 0%, #ec4899 60%, #f97316 100%)",
          display: "grid",
          placeItems: "center",
          boxShadow: "0 6px 20px rgba(124, 58, 237, 0.45)",
          flexShrink: 0,
        }}
      >
        <svg
          width={compact ? 20 : 24}
          height={compact ? 20 : 24}
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M6.5 11.5C5.1 11.5 4 10.4 4 9C4 7.7 5 6.6 6.3 6.5C6.8 4.5 8.6 3 10.8 3C11.9 3 12.9 3.4 13.7 4.1C14.3 3.7 15 3.5 15.8 3.5C18.1 3.5 20 5.4 20 7.7C20 9.8 18.4 11.5 16.3 11.5H6.5Z"
            fill="#FFFFFF"
          />
          <path
            d="M5.5 14.5H18.5C18.5 18 15.6 20.5 12 20.5C8.4 20.5 5.5 18 5.5 14.5Z"
            fill="#FDE68A"
          />
          <circle cx="9.5" cy="16.5" r="1" fill="#6D28D9" />
          <circle cx="14.5" cy="16.5" r="1" fill="#6D28D9" />
        </svg>
      </div>
      <div className="lh-1">
        <span
          className="tg-display-font fw-bold"
          style={{ fontSize: compact ? "1.05rem" : "1.25rem", color: "#fff" }}
        >
          Twiggy{" "}
          <span
            style={{
              background: "linear-gradient(120deg, #fbbf24, #f97316, #f472b6)",
              WebkitBackgroundClip: "text",
              backgroundClip: "text",
              color: "transparent",
            }}
          >
            Genie
          </span>
        </span>
      </div>
    </div>
  );
}

export function GenieMascot({ size = 210 }) {
  return (
    <motion.div
      animate={{ y: [0, -10, 0] }}
      transition={{ duration: 4.4, repeat: Infinity, ease: "easeInOut" }}
      style={{ width: size, height: size, marginInline: "auto" }}
      aria-label="Twiggy Genie mascot illustration"
    >
      <svg viewBox="0 0 260 260" fill="none" className="w-100 h-100">
        <defs>
          <radialGradient id="tgAura" cx="50%" cy="48%" r="50%">
            <stop offset="0%" stopColor="#9333EA" stopOpacity="0.6" />
            <stop offset="55%" stopColor="#EC4899" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#0B0719" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="tgTurban" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#A855F7" />
            <stop offset="100%" stopColor="#5B21B6" />
          </linearGradient>
          <linearGradient id="tgSwirl" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#FBBF24" />
            <stop offset="50%" stopColor="#F97316" />
            <stop offset="100%" stopColor="#EC4899" />
          </linearGradient>
          <linearGradient id="tgFace" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#FDE2C8" />
            <stop offset="100%" stopColor="#F3B88C" />
          </linearGradient>
        </defs>

        <circle cx="130" cy="130" r="118" fill="url(#tgAura)" />

        {/* Sparkle Stars */}
        <circle cx="42" cy="70" r="3" fill="#FBBF24" />
        <circle cx="218" cy="64" r="3.5" fill="#F472B6" />
        <circle cx="226" cy="154" r="2.5" fill="#A78BFA" />
        <circle cx="36" cy="166" r="2.5" fill="#F97316" />

        {/* Glowing Magic Swirl Base */}
        <ellipse
          cx="130"
          cy="214"
          rx="78"
          ry="17"
          stroke="url(#tgSwirl)"
          strokeWidth="6"
          strokeLinecap="round"
          opacity="0.92"
        />
        <ellipse
          cx="130"
          cy="205"
          rx="54"
          ry="11"
          stroke="#FDE68A"
          strokeWidth="3"
          strokeDasharray="10 8"
          opacity="0.7"
        />

        {/* Genie Vest & Torso */}
        <path
          d="M84 198C88 158 104 146 130 146C156 146 172 158 176 198H84Z"
          fill="url(#tgTurban)"
          stroke="#FBBF24"
          strokeWidth="2.5"
        />
        <path
          d="M112 148L130 184L148 148"
          fill="#EC4899"
          opacity="0.65"
        />

        {/* Cloche Tray in Hand */}
        <path
          d="M168 158C168 141 182 128 200 128C218 128 232 141 232 158H168Z"
          fill="#E2E8F0"
          stroke="#FBBF24"
          strokeWidth="2"
        />
        <circle cx="200" cy="124" r="5" fill="#FBBF24" />
        <rect x="160" y="158" width="80" height="7" rx="3.5" fill="#FBBF24" />

        {/* Head & Warm Smile */}
        <circle cx="130" cy="108" r="40" fill="url(#tgFace)" />
        <ellipse cx="115" cy="106" rx="4.5" ry="5.5" fill="#1E103D" />
        <ellipse cx="145" cy="106" rx="4.5" ry="5.5" fill="#1E103D" />
        <circle cx="116.5" cy="104" r="1.6" fill="#FFFFFF" />
        <circle cx="146.5" cy="104" r="1.6" fill="#FFFFFF" />
        <path
          d="M117 121C121 128 139 128 143 121"
          stroke="#7C2D12"
          strokeWidth="3.5"
          strokeLinecap="round"
        />

        {/* Chef-Jeweled Purple Turban */}
        <path
          d="M84 96C82 64 104 42 130 42C156 42 178 64 176 96C160 88 100 88 84 96Z"
          fill="url(#tgTurban)"
          stroke="#C4B5FD"
          strokeWidth="2"
        />
        <path
          d="M96 76C116 68 144 68 164 76"
          stroke="#FBBF24"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <polygon points="130,52 138,64 130,76 122,64" fill="#F97316" stroke="#FDE68A" strokeWidth="1.5" />
      </svg>
    </motion.div>
  );
}
