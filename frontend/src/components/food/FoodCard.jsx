import { useState } from "react";
import { AlertTriangle, Clock, Flame, Plus, Star } from "lucide-react";
import { motion } from "framer-motion";
import { useApp } from "../../context/AppContext";
import { getFoodVisual } from "../../assets/dishVisuals";

export function FoodCard({
  dish,
  restaurantName,
  restaurantCuisine,
  disabled = false,
  index = 0,
}) {
  const { addToCart } = useApp();
  const [adding, setAdding] = useState(false);

  const dietType =
    dish.veg_type === "nonveg" ? "nonveg" : dish.veg_type === "egg" ? "egg" : "veg";
  const imageSrc = getFoodVisual({ cuisine: restaurantCuisine || "", name: dish.name });

  const handleAdd = async () => {
    if (adding || disabled) return;
    setAdding(true);
    await addToCart({
      dishId: dish.id,
      restaurantId: dish.restaurant_id,
      quantity: 1,
      dishName: dish.name,
    });
    setAdding(false);
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, delay: Math.min(index * 0.03, 0.18) }}
      className="tg-glass-card tg-glass-card--interactive p-3 d-flex gap-3 align-items-center"
    >
      <img src={imageSrc} alt={dish.name} className="tg-dish-square" loading="lazy" />

      <div className="flex-grow-1 min-w-0">
        <div className="d-flex align-items-center gap-2 mb-1">
          <span className={`tg-diet-mark tg-diet-mark--${dietType}`} title={dish.veg_type} />
          <h4 className="h6 fw-bold mb-0 text-white text-truncate">{dish.name}</h4>
          {dish.jain_friendly && (
            <span className="tg-status-pill tg-status-pill--warn" style={{ fontSize: "0.65rem" }}>
              Jain
            </span>
          )}
        </div>

        {restaurantName && (
          <div className="small tg-text-muted mb-1 text-truncate">{restaurantName}</div>
        )}

        <div className="d-flex flex-wrap align-items-center gap-2 small tg-text-secondary mb-2">
          <span className="d-inline-flex align-items-center gap-1">
            <Clock size={12} />
            {dish.prep_minutes}m
          </span>
          <span className="d-inline-flex align-items-center gap-1">
            <Star size={12} color="#fbbf24" fill="#fbbf24" />
            {Number(dish.rating).toFixed(1)}
          </span>
          {dish.spice_level > 0 && (
            <span className="d-inline-flex align-items-center gap-1 text-warning">
              <Flame size={12} />
              Spice {dish.spice_level}/5
            </span>
          )}
        </div>

        {dish.allergens?.length > 0 && (
          <div className="small text-warning mb-2 d-flex align-items-center gap-1">
            <AlertTriangle size={12} />
            <span>Allergens: {dish.allergens.join(", ")}</span>
          </div>
        )}

        <div className="d-flex align-items-center justify-content-between gap-2">
          <span className="fw-bold text-white" style={{ fontSize: "1rem" }}>
            ₹{dish.price}
          </span>

          <button
            type="button"
            className="tg-btn tg-btn--primary tg-btn--sm"
            onClick={handleAdd}
            disabled={adding || disabled}
            aria-label={`Add ${dish.name} to cart`}
          >
            <Plus size={15} />
            <span>{adding ? "Adding..." : disabled ? "Closed" : "Add"}</span>
          </button>
        </div>
      </div>
    </motion.div>
  );
}
