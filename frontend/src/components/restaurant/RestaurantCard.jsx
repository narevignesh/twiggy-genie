import { Link } from "react-router-dom";
import { Clock, Heart, MapPin, Star } from "lucide-react";
import { motion } from "framer-motion";
import { useApp } from "../../context/AppContext";
import { getFoodVisual } from "../../assets/dishVisuals";

export function RestaurantCard({ restaurant, index = 0 }) {
  const { favorites, toggleFavorite } = useApp();
  const isFav = favorites.includes(restaurant.id);
  const priceSymbols = "₹".repeat(Math.max(1, restaurant.price_band || 2));
  const etaMinutes = restaurant.eta?.eta_minutes;
  const imageSrc = getFoodVisual({ cuisine: restaurant.cuisine, name: restaurant.name });

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, delay: Math.min(index * 0.04, 0.2) }}
      className="tg-glass-card tg-glass-card--interactive p-3 d-flex flex-column h-100"
    >
      <div className="position-relative mb-3">
        <Link to={`/restaurants/${restaurant.id}`}>
          <img
            src={imageSrc}
            alt={restaurant.name}
            className="tg-food-thumb"
            loading="lazy"
          />
        </Link>

        <div className="position-absolute top-0 start-0 end-0 d-flex justify-content-between align-items-start p-2">
          <span
            className={`tg-status-pill ${
              restaurant.is_open ? "tg-status-pill--open" : "tg-status-pill--closed"
            }`}
          >
            {restaurant.is_open ? "Open Now" : "Closed"}
          </span>

          <button
            type="button"
            className="tg-icon-btn"
            style={{ width: 34, height: 34, background: "rgba(11, 7, 25, 0.72)" }}
            onClick={() => toggleFavorite(restaurant.id)}
            aria-label={isFav ? "Remove from favorites" : "Add to favorites"}
          >
            <Heart
              size={16}
              fill={isFav ? "#ec4899" : "none"}
              color={isFav ? "#ec4899" : "#f8f7ff"}
            />
          </button>
        </div>
      </div>

      <Link to={`/restaurants/${restaurant.id}`} className="flex-grow-1 d-flex flex-column">
        <div className="d-flex align-items-start justify-content-between gap-2 mb-1">
          <h3 className="h6 fw-bold mb-0 text-white">{restaurant.name}</h3>
          <span
            className="d-inline-flex align-items-center gap-1 px-2 py-1 rounded-pill small fw-bold"
            style={{
              background: "rgba(251, 191, 36, 0.16)",
              color: "#fbbf24",
              fontSize: "0.78rem",
              flexShrink: 0,
            }}
          >
            <Star size={13} fill="#fbbf24" />
            {Number(restaurant.rating).toFixed(1)}
          </span>
        </div>

        <div className="small tg-text-lavender mb-2">
          {restaurant.cuisine} · {priceSymbols}
          {restaurant.jain_friendly_count > 0 ? " · Jain Options" : ""}
        </div>

        <p
          className="small tg-text-muted mb-3 flex-grow-1"
          style={{
            lineHeight: 1.45,
            display: "-webkit-box",
            WebkitLineClamp: 2,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}
        >
          {restaurant.description}
        </p>

        <div className="d-flex align-items-center justify-content-between pt-2 border-top border-secondary border-opacity-25 small tg-text-muted">
          <span className="d-inline-flex align-items-center gap-1">
            <Clock size={14} color="#fbbf24" />
            {etaMinutes !== undefined ? `${etaMinutes} min` : restaurant.open_hours}
          </span>
          <span className="d-inline-flex align-items-center gap-1">
            <MapPin size={14} color="#a78bfa" />
            {restaurant.city}
          </span>
        </div>
      </Link>
    </motion.div>
  );
}
