import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { AlertCircle, ArrowLeft, Clock, MapPin, ShoppingBag, Star } from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { GlassCard, RestaurantGridSkeleton } from "../components/common/UIComponents";
import { FoodCard } from "../components/food/FoodCard";
import { getFoodVisual } from "../assets/dishVisuals";
import { useApp } from "../context/AppContext";
import {
  getRestaurantAvailability,
  getRestaurantById,
} from "../services/restaurantService";
import { getRestaurantMenu } from "../services/menuService";
import { normalizeApiError } from "../services/api";

const TABS = [
  { id: "menu", label: "Menu" },
  { id: "reviews", label: "Reviews" },
  { id: "info", label: "Info" },
];

export default function RestaurantDetails() {
  const { restaurantId } = useParams();
  const { totalCount, subtotal } = useApp();

  const [activeTab, setActiveTab] = useState("menu");
  const [restaurant, setRestaurant] = useState(null);
  const [availability, setAvailability] = useState(null);
  const [dishes, setDishes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadDetails = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [detailData, availData, menuData] = await Promise.all([
        getRestaurantById(restaurantId),
        getRestaurantAvailability(restaurantId),
        getRestaurantMenu(restaurantId, { page_size: 100 }),
      ]);
      setRestaurant(detailData);
      setAvailability(availData);
      setDishes(menuData.items || []);
    } catch (err) {
      setError(normalizeApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, [restaurantId]);

  useEffect(() => {
    loadDetails();
  }, [loadDetails]);

  if (loading) {
    return (
      <MainLayout>
        <RestaurantGridSkeleton count={3} />
      </MainLayout>
    );
  }

  if (error || !restaurant) {
    return (
      <MainLayout>
        <div className="mb-3">
          <Link to="/home" className="tg-btn tg-btn--glass tg-btn--sm">
            <ArrowLeft size={16} />
            <span>Back to Restaurants</span>
          </Link>
        </div>
        <GlassCard className="p-4 text-center">
          <div className="d-inline-flex align-items-center gap-2 text-danger mb-2">
            <AlertCircle size={18} />
            <span className="fw-semibold">{error || "Restaurant not found."}</span>
          </div>
        </GlassCard>
      </MainLayout>
    );
  }

  const heroImg = getFoodVisual({ cuisine: restaurant.cuisine, name: restaurant.name });

  return (
    <MainLayout>
      <div className="mb-3 d-flex justify-content-between align-items-center flex-wrap gap-2">
        <Link to="/home" className="tg-btn tg-btn--glass tg-btn--sm">
          <ArrowLeft size={16} />
          <span>Back to Restaurants</span>
        </Link>
        <Link
          to={`/menu?restaurantId=${restaurant.id}`}
          className="small fw-semibold tg-text-lavender"
        >
          Filter Menu with Diet/Allergens →
        </Link>
      </div>

      {/* Hero Banner */}
      <GlassCard accent className="p-0 overflow-hidden mb-4">
        <div className="position-relative">
          <img
            src={heroImg}
            alt={restaurant.name}
            className="w-100"
            style={{ height: 260, objectFit: "cover" }}
          />
          <div
            style={{
              position: "absolute",
              inset: 0,
              background:
                "linear-gradient(180deg, rgba(11,7,25,0.18) 0%, rgba(11,7,25,0.92) 95%)",
            }}
          />
          <div className="position-absolute bottom-0 start-0 end-0 p-4">
            <div className="d-flex flex-wrap align-items-center justify-content-between gap-2">
              <div>
                <h1 className="h2 fw-bold text-white mb-1">{restaurant.name}</h1>
                <div className="d-flex flex-wrap align-items-center gap-3 small tg-text-lavender">
                  <span className="d-inline-flex align-items-center gap-1 text-warning fw-bold">
                    <Star size={15} fill="#fbbf24" />
                    {Number(restaurant.rating).toFixed(1)}
                  </span>
                  <span className="d-inline-flex align-items-center gap-1">
                    <Clock size={15} />
                    {restaurant.eta?.eta_minutes ?? Math.round(restaurant.avg_prep_minutes)} min ETA
                  </span>
                  <span className="d-inline-flex align-items-center gap-1">
                    <MapPin size={15} />
                    {restaurant.city} · {restaurant.cuisine}
                  </span>
                </div>
              </div>

              <span
                className={`tg-status-pill ${
                  restaurant.accepting_orders ? "tg-status-pill--open" : "tg-status-pill--closed"
                }`}
              >
                {restaurant.accepting_orders ? "Open for Orders" : "Closed / Not Accepting Orders"}
              </span>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* Tabs */}
      <div className="d-flex gap-2 mb-4">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`tg-chip ${activeTab === tab.id ? "active" : ""}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "menu" && (
        <div className="row g-3">
          {dishes.map((dish, idx) => (
            <div className="col-md-6" key={dish.id}>
              <FoodCard
                dish={dish}
                restaurantName={restaurant.name}
                restaurantCuisine={restaurant.cuisine}
                disabled={!restaurant.is_open}
                index={idx}
              />
            </div>
          ))}
        </div>
      )}

      {activeTab === "reviews" && (
        <GlassCard className="p-4">
          <div className="d-flex align-items-center gap-2 mb-2">
            <Star size={18} color="#fbbf24" fill="#fbbf24" />
            <h2 className="h5 fw-bold text-white mb-0">
              Aggregate Rating: {Number(restaurant.rating).toFixed(1)} / 5.0
            </h2>
          </div>
          <p className="small tg-text-muted mb-0">
            Written customer review endpoints are unavailable in the current backend API; only
            verified aggregate dataset ratings are displayed.
          </p>
        </GlassCard>
      )}

      {activeTab === "info" && (
        <GlassCard className="p-4">
          <h2 className="h5 fw-bold mb-2">Kitchen Details</h2>
          <p className="small tg-text-secondary mb-3">{restaurant.description}</p>
          <div className="row g-3 small">
            <div className="col-sm-3">
              <div className="tg-text-muted">Open Hours</div>
              <div className="fw-semibold text-white">{restaurant.open_hours}</div>
            </div>
            <div className="col-sm-3">
              <div className="tg-text-muted">Prep Range</div>
              <div className="fw-semibold text-white">
                {restaurant.min_prep_minutes ?? restaurant.eta?.prep_minutes}–
                {restaurant.max_prep_minutes ?? restaurant.eta?.prep_minutes} mins
              </div>
            </div>
            <div className="col-sm-3">
              <div className="tg-text-muted">Veg / Jain Dishes</div>
              <div className="fw-semibold text-white">
                {availability?.veg_dish_count ?? restaurant.veg_dish_count} veg ·{" "}
                {availability?.jain_friendly_count ?? restaurant.jain_friendly_count} Jain
              </div>
            </div>
            <div className="col-sm-3">
              <div className="tg-text-muted">ETA Basis</div>
              <div className="fw-semibold text-white">
                {restaurant.eta?.eta_basis?.replaceAll("_", " ")}
              </div>
            </div>
          </div>
        </GlassCard>
      )}

      {totalCount > 0 && (
        <GlassCard accent className="p-3 mt-4 d-flex align-items-center justify-content-between flex-wrap gap-2">
          <div>
            <div className="fw-bold text-white">
              {totalCount} item{totalCount > 1 ? "s" : ""} in cart · ₹{subtotal}
            </div>
            <div className="small tg-text-muted">Proceed to review delivery fee and guardrails</div>
          </div>
          <Link to="/cart" className="tg-btn tg-btn--warm">
            <ShoppingBag size={17} />
            <span>View Cart</span>
          </Link>
        </GlassCard>
      )}
    </MainLayout>
  );
}
