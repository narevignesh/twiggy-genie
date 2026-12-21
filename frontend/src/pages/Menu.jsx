import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AlertCircle } from "lucide-react";
import { MainLayout } from "../layouts/MainLayout";
import { FilterChips, SearchBar } from "../components/common/SearchAndFilters";
import { GlassCard, RestaurantGridSkeleton } from "../components/common/UIComponents";
import { FoodCard } from "../components/food/FoodCard";
import { listRestaurants } from "../services/restaurantService";
import { getRestaurantMenu } from "../services/menuService";
import { normalizeApiError } from "../services/api";
import { useApp } from "../context/AppContext";

const DIET_OPTIONS = [
  { id: "all", label: "All Dishes" },
  { id: "veg", label: "Veg", dot: "veg" },
  { id: "egg", label: "Egg", dot: "egg" },
  { id: "nonveg", label: "Non-Veg", dot: "nonveg" },
  { id: "jain", label: "Jain Friendly" },
];

const PRICE_OPTIONS = [
  { id: "all", label: "Any Price" },
  { id: "200", label: "Under ₹200" },
  { id: "300", label: "Under ₹300" },
];

export default function Menu() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { profile } = useApp();

  const [restaurants, setRestaurants] = useState([]);
  const [selectedRestaurantId, setSelectedRestaurantId] = useState(
    searchParams.get("restaurantId") || ""
  );
  const [menuContext, setMenuContext] = useState(null);
  const [dishes, setDishes] = useState([]);

  const [search, setSearch] = useState("");
  const [dietFilter, setDietFilter] = useState("all");
  const [priceFilter, setPriceFilter] = useState("all");
  const [excludeMyAllergens, setExcludeMyAllergens] = useState(true);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    async function loadRestaurantsList() {
      try {
        const res = await listRestaurants({ page_size: 100, sort_by: "rating", sort_order: "desc" });
        if (!active) return;
        const items = res.items || [];
        setRestaurants(items);
        setSelectedRestaurantId((current) => {
          if (current && items.some((r) => r.id === current)) return current;
          const firstOpen = items.find((r) => r.is_open) || items[0];
          return firstOpen ? firstOpen.id : "";
        });
      } catch (err) {
        if (active) setError(normalizeApiError(err).message);
      }
    }
    loadRestaurantsList();
    return () => {
      active = false;
    };
  }, []);

  const loadMenu = useCallback(async () => {
    if (!selectedRestaurantId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const params = { page_size: 50, sort_by: "rating", sort_order: "desc" };
      if (search.trim()) params.q = search.trim();
      if (dietFilter === "veg" || dietFilter === "egg" || dietFilter === "nonveg") {
        params.veg_type = dietFilter;
      } else if (dietFilter === "jain") {
        params.veg_type = "veg";
        params.jain_friendly = true;
      }
      if (priceFilter !== "all") {
        params.max_price = Number(priceFilter);
      }
      if (excludeMyAllergens && profile?.allergens?.length) {
        params.exclude_allergens = profile.allergens.join(",");
      }

      const data = await getRestaurantMenu(selectedRestaurantId, params);
      setMenuContext(data);
      setDishes(data.items || []);
    } catch (err) {
      setError(normalizeApiError(err).message);
    } finally {
      setLoading(false);
    }
  }, [selectedRestaurantId, search, dietFilter, priceFilter, excludeMyAllergens, profile]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      loadMenu();
    }, 200);
    return () => window.clearTimeout(timer);
  }, [loadMenu]);

  return (
    <MainLayout>
      <div className="mb-4">
        <h1 className="h3 fw-bold text-white mb-1">Menu &amp; Dietary Explorer</h1>
        <p className="small tg-text-muted mb-3">
          Select any restaurant to explore real dishes filtered via `/api/restaurants/&#123;id&#125;/menu`.
        </p>

        <div className="row g-3 align-items-center mb-3">
          <div className="col-md-5">
            <select
              className="tg-input"
              aria-label="Select restaurant"
              value={selectedRestaurantId}
              onChange={(e) => {
                setSelectedRestaurantId(e.target.value);
                setSearchParams({ restaurantId: e.target.value });
              }}
            >
              {restaurants.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name} ({r.city} · {r.cuisine}){r.is_open ? "" : " [Closed]"}
                </option>
              ))}
            </select>
          </div>
          <div className="col-md-7">
            <SearchBar
              value={search}
              onChange={setSearch}
              placeholder="Search dishes in this restaurant..."
            />
          </div>
        </div>

        <div className="d-flex flex-wrap align-items-center justify-content-between gap-2 mb-2">
          <FilterChips
            options={DIET_OPTIONS}
            selected={dietFilter}
            onSelect={setDietFilter}
          />
          <FilterChips
            options={PRICE_OPTIONS}
            selected={priceFilter}
            onSelect={setPriceFilter}
          />
        </div>

        {profile?.allergens?.length > 0 && (
          <div className="mt-2">
            <button
              type="button"
              className={`tg-chip ${excludeMyAllergens ? "active" : ""}`}
              onClick={() => setExcludeMyAllergens((v) => !v)}
            >
              <span>Exclude my allergens ({profile.allergens.join(", ")})</span>
            </button>
          </div>
        )}
      </div>

      {error && (
        <GlassCard className="p-4 text-center mb-3">
          <div className="d-inline-flex align-items-center gap-2 text-danger">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        </GlassCard>
      )}

      {loading ? (
        <RestaurantGridSkeleton count={3} />
      ) : dishes.length === 0 ? (
        <GlassCard className="p-4 text-center">
          <p className="text-white fw-semibold mb-2">No dishes matched your current filters.</p>
          <button
            type="button"
            className="tg-btn tg-btn--primary tg-btn--sm"
            onClick={() => {
              setSearch("");
              setDietFilter("all");
              setPriceFilter("all");
            }}
          >
            Clear Dish Filters
          </button>
        </GlassCard>
      ) : (
        <div className="row g-3">
          {dishes.map((dish, idx) => (
            <div className="col-md-6 col-xl-4" key={dish.id}>
              <FoodCard
                dish={dish}
                restaurantName={menuContext?.restaurant_name}
                restaurantCuisine={menuContext?.cuisine}
                disabled={menuContext ? !menuContext.is_open : false}
                index={idx}
              />
            </div>
          ))}
        </div>
      )}
    </MainLayout>
  );
}
