import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowRight, Bot, RefreshCw, Sparkles } from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { FilterChips, SearchBar } from "../components/common/SearchAndFilters";
import { GlassCard, RestaurantGridSkeleton } from "../components/common/UIComponents";
import { RestaurantCard } from "../components/restaurant/RestaurantCard";
import { CUISINE_CATEGORIES, HERO_BANNER_IMAGE } from "../assets/dishVisuals";
import { listRestaurants } from "../services/restaurantService";
import { normalizeApiError } from "../services/api";
import { useApp } from "../context/AppContext";

const CITY_OPTIONS = [
  { id: "", label: "All Cities" },
  { id: "Bengaluru", label: "Bengaluru" },
  { id: "Mumbai", label: "Mumbai" },
  { id: "Delhi", label: "Delhi" },
  { id: "Hyderabad", label: "Hyderabad" },
  { id: "Chennai", label: "Chennai" },
  { id: "Pune", label: "Pune" },
];

export default function Home() {
  const { profile } = useApp();
  const [query, setQuery] = useState("");
  const [selectedCuisine, setSelectedCuisine] = useState("");
  const [selectedCity, setSelectedCity] = useState("");
  const [vegOnly, setVegOnly] = useState(false);
  const [openOnly, setOpenOnly] = useState(true);
  const [maxEta, setMaxEta] = useState(null);
  const [page, setPage] = useState(1);

  const [restaurants, setRestaurants] = useState([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = {
        page,
        page_size: 12,
        sort_by: "rating",
        sort_order: "desc",
      };
      if (query.trim()) params.q = query.trim();
      if (selectedCuisine) params.cuisine = selectedCuisine;
      if (selectedCity) params.city = selectedCity;
      if (vegOnly) params.veg_only = true;
      if (openOnly) params.is_open = true;
      if (maxEta) params.max_eta = maxEta;
      if (profile?.lat !== undefined && profile?.lat !== null && profile?.lng !== null) {
        params.lat = profile.lat;
        params.lng = profile.lng;
      }

      const data = await listRestaurants(params);
      setRestaurants(data.items || []);
      setTotal(data.total || 0);
      setTotalPages(Math.max(1, data.total_pages || 1));
    } catch (err) {
      const normalized = normalizeApiError(err);
      setError(normalized.message);
    } finally {
      setLoading(false);
    }
  }, [query, selectedCuisine, selectedCity, vegOnly, openOnly, maxEta, page, profile]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadRestaurants();
    }, 220);
    return () => window.clearTimeout(timer);
  }, [loadRestaurants]);

  return (
    <MainLayout>
      {/* Search Bar */}
      <div className="mb-3">
        <SearchBar
          value={query}
          onChange={(val) => {
            setQuery(val);
            setPage(1);
          }}
          placeholder="Search restaurants, cuisines, or cities..."
        />
      </div>

      {/* City & Quick Toggles */}
      <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-4">
        <FilterChips
          options={CITY_OPTIONS}
          selected={selectedCity}
          onSelect={(val) => {
            setSelectedCity(val);
            setPage(1);
          }}
        />
        <div className="d-flex gap-2">
          <button
            type="button"
            className={`tg-chip ${vegOnly ? "active" : ""}`}
            onClick={() => {
              setVegOnly((v) => !v);
              setPage(1);
            }}
          >
            <span className="tg-diet-mark tg-diet-mark--veg" />
            <span>Veg Available</span>
          </button>
          <button
            type="button"
            className={`tg-chip ${openOnly ? "active" : ""}`}
            onClick={() => {
              setOpenOnly((v) => !v);
              setPage(1);
            }}
          >
            <span>Open Only</span>
          </button>
          <button
            type="button"
            className={`tg-chip ${maxEta === 35 ? "active" : ""}`}
            onClick={() => {
              setMaxEta((v) => (v === 35 ? null : 35));
              setPage(1);
            }}
          >
            <span>ETA ≤ 35m</span>
          </button>
        </div>
      </div>

      {/* Hero Banner */}
      <GlassCard accent className="p-0 overflow-hidden mb-4">
        <div className="row g-0 align-items-center">
          <div className="col-lg-6 p-4 p-md-5">
            <span className="tg-status-pill tg-status-pill--warn mb-2">
              <Sparkles size={13} />
              Fresh Kitchens Near You
            </span>
            <h1 className="display-6 fw-bold text-white mb-2">
              Good Food, <span className="tg-text-gradient">Good Mood!</span>
            </h1>
            <p className="small tg-text-secondary mb-4" style={{ maxWidth: 440 }}>
              Browse curated restaurants, filter dishes for{" "}
              <strong className="text-white">{(profile?.diet || "veg").toUpperCase()}</strong>{" "}
              preferences, or let your AI food assistant order safely for you.
            </p>
            <div className="d-flex flex-wrap gap-2">
              <Link to="/menu" className="tg-btn tg-btn--warm">
                <span>Explore Menus</span>
                <ArrowRight size={17} />
              </Link>
              <Link to="/ai-chat" className="tg-btn tg-btn--glass">
                <Bot size={17} />
                <span>Ask AI Genie</span>
              </Link>
            </div>
          </div>

          <div className="col-lg-6">
            <img
              src={HERO_BANNER_IMAGE}
              alt="Gourmet burger and wood-fired pizza hero feast"
              className="w-100"
              style={{ maxHeight: 300, objectFit: "cover" }}
            />
          </div>
        </div>
      </GlassCard>

      {/* Popular Cuisines */}
      <section className="mb-4">
        <div className="d-flex align-items-center justify-content-between mb-3">
          <h2 className="h5 fw-bold mb-0">Filter by Cuisine</h2>
          {selectedCuisine && (
            <button
              type="button"
              className="btn btn-link btn-sm text-decoration-none tg-text-lavender p-0"
              onClick={() => {
                setSelectedCuisine("");
                setPage(1);
              }}
            >
              Clear cuisine
            </button>
          )}
        </div>

        <div className="row g-2 g-md-3">
          {CUISINE_CATEGORIES.map((cuisine) => {
            const active = selectedCuisine === cuisine.id;
            return (
              <div className="col-4 col-md-2" key={cuisine.id}>
                <button
                  type="button"
                  onClick={() => {
                    setSelectedCuisine((prev) => (prev === cuisine.id ? "" : cuisine.id));
                    setPage(1);
                  }}
                  className={`tg-glass-card w-100 p-2 text-center border-1 ${
                    active ? "border-warning" : ""
                  }`}
                  style={{
                    background: active
                      ? "linear-gradient(150deg, rgba(124,58,237,0.45), rgba(236,72,153,0.28))"
                      : undefined,
                  }}
                >
                  <img
                    src={cuisine.image}
                    alt={cuisine.label}
                    className="mx-auto mb-2"
                    style={{
                      width: 58,
                      height: 58,
                      borderRadius: "50%",
                      objectFit: "cover",
                      border: "2px solid rgba(251, 191, 36, 0.35)",
                    }}
                  />
                  <div className="small fw-semibold text-white text-truncate">
                    {cuisine.label}
                  </div>
                </button>
              </div>
            );
          })}
        </div>
      </section>

      {/* Top Restaurants */}
      <section>
        <div className="d-flex align-items-center justify-content-between mb-3 flex-wrap gap-2">
          <div>
            <h2 className="h5 fw-bold mb-0">Restaurants ({total})</h2>
            <p className="small tg-text-muted mb-0">
              Page {page} of {totalPages} · Real backend ratings &amp; ETA
            </p>
          </div>
          <Link to="/menu" className="small fw-semibold tg-text-lavender">
            Dish Filter Explorer →
          </Link>
        </div>

        {error && (
          <GlassCard className="p-4 text-center mb-3">
            <div className="d-inline-flex align-items-center gap-2 text-danger mb-2">
              <AlertCircle size={18} />
              <span className="fw-semibold">{error}</span>
            </div>
            <div>
              <button
                type="button"
                className="tg-btn tg-btn--primary tg-btn--sm"
                onClick={loadRestaurants}
              >
                <RefreshCw size={14} />
                <span>Retry</span>
              </button>
            </div>
          </GlassCard>
        )}

        {loading ? (
          <RestaurantGridSkeleton count={6} />
        ) : restaurants.length === 0 ? (
          <GlassCard className="p-4 text-center">
            <p className="mb-2 text-white fw-semibold">No matching restaurants found.</p>
            <button
              type="button"
              className="tg-btn tg-btn--primary tg-btn--sm"
              onClick={() => {
                setQuery("");
                setSelectedCuisine("");
                setSelectedCity("");
                setVegOnly(false);
                setOpenOnly(true);
                setPage(1);
              }}
            >
              Reset Filters
            </button>
          </GlassCard>
        ) : (
          <>
            <div className="tg-grid-restaurants">
              {restaurants.map((restaurant, idx) => (
                <RestaurantCard key={restaurant.id} restaurant={restaurant} index={idx} />
              ))}
            </div>

            {totalPages > 1 && (
              <div className="d-flex justify-content-center align-items-center gap-3 mt-4">
                <button
                  type="button"
                  className="tg-btn tg-btn--glass tg-btn--sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <span className="small tg-text-lavender">
                  Page {page} / {totalPages}
                </span>
                <button
                  type="button"
                  className="tg-btn tg-btn--glass tg-btn--sm"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                >
                  Next
                </button>
              </div>
            )}
          </>
        )}
      </section>
    </MainLayout>
  );
}
