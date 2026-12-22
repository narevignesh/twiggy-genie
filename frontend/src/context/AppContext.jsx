import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import {
  getStoredToken,
  normalizeApiError,
  setStoredToken,
  setUnauthorizedListener,
} from "../services/api";
import {
  fetchCurrentUser,
  fetchUserProfile,
  loginUser,
  patchUserProfile,
  registerUser,
} from "../services/authService";
import {
  addCartItem,
  clearCart as clearCartApi,
  getCart,
  removeCartItem as removeCartItemApi,
  updateCartItemQuantity,
} from "../services/cartService";

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [cart, setCart] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [cartLoading, setCartLoading] = useState(false);
  const [favorites, setFavorites] = useState([]);
  const [toasts, setToasts] = useState([]);
  const [theme, setTheme] = useState(() => {
    try {
      const saved = window.localStorage.getItem("tg_theme");
      return saved === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      window.localStorage.setItem("tg_theme", theme);
    } catch {
      // ignore storage limits
    }
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    (title, message, tone = "info") => {
      const id = `${Date.now()}-${Math.random().toString(16).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, title, message, tone }]);
      window.setTimeout(() => {
        dismissToast(id);
      }, 4200);
    },
    [dismissToast]
  );

  const loadFavoritesForUser = useCallback((userId) => {
    if (!userId) {
      setFavorites([]);
      return;
    }
    try {
      const raw = window.localStorage.getItem(`tg_favs_${userId}`);
      setFavorites(raw ? JSON.parse(raw) : []);
    } catch {
      setFavorites([]);
    }
  }, []);

  const toggleFavorite = useCallback(
    (restaurantId) => {
      if (!user?.id) return;
      setFavorites((prev) => {
        const next = prev.includes(restaurantId)
          ? prev.filter((id) => id !== restaurantId)
          : [...prev, restaurantId];
        try {
          window.localStorage.setItem(`tg_favs_${user.id}`, JSON.stringify(next));
        } catch {
          // ignore storage limits
        }
        return next;
      });
    },
    [user?.id]
  );

  const clearSessionState = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setProfile(null);
    setCart(null);
    setFavorites([]);
  }, []);

  const refreshCart = useCallback(async () => {
    if (!getStoredToken()) {
      setCart(null);
      return null;
    }
    setCartLoading(true);
    try {
      const data = await getCart();
      setCart(data);
      return data;
    } catch (err) {
      const norm = normalizeApiError(err);
      if (norm.status !== 401) {
        showToast("Cart sync failed", norm.message, "warn");
      }
      return null;
    } finally {
      setCartLoading(false);
    }
  }, [showToast]);

  const refreshProfile = useCallback(async () => {
    if (!getStoredToken()) {
      setProfile(null);
      return null;
    }
    const data = await fetchUserProfile();
    setProfile(data);
    return data;
  }, []);

  const hydrateAuthenticatedUser = useCallback(
    async (knownUser = null) => {
      const me = knownUser || (await fetchCurrentUser());
      setUser(me);
      loadFavoritesForUser(me.id);
      const [prof, cartData] = await Promise.all([
        fetchUserProfile().catch(() => null),
        getCart().catch(() => null),
      ]);
      if (prof) setProfile(prof);
      if (cartData) setCart(cartData);
      return me;
    },
    [loadFavoritesForUser]
  );

  useEffect(() => {
    setUnauthorizedListener((reason) => {
      clearSessionState();
      showToast("Session expired", reason, "warn");
    });
    return () => setUnauthorizedListener(null);
  }, [clearSessionState, showToast]);

  useEffect(() => {
    let mounted = true;
    async function restoreSession() {
      const token = getStoredToken();
      if (!token) {
        if (mounted) setAuthLoading(false);
        return;
      }
      try {
        await hydrateAuthenticatedUser();
      } catch {
        clearSessionState();
      } finally {
        if (mounted) setAuthLoading(false);
      }
    }
    restoreSession();
    return () => {
      mounted = false;
    };
  }, [clearSessionState, hydrateAuthenticatedUser]);

  const login = useCallback(
    async ({ email, password }) => {
      const tokenRes = await loginUser({ email, password });
      setStoredToken(tokenRes.access_token);
      await hydrateAuthenticatedUser(tokenRes.user);
      return tokenRes.user;
    },
    [hydrateAuthenticatedUser]
  );

  const register = useCallback(
    async (payload) => {
      const tokenRes = await registerUser(payload);
      setStoredToken(tokenRes.access_token);
      await hydrateAuthenticatedUser(tokenRes.user);
      return tokenRes.user;
    },
    [hydrateAuthenticatedUser]
  );

  const logout = useCallback(
    (message = "You have been signed out.") => {
      clearSessionState();
      showToast("Signed Out", message, "info");
    },
    [clearSessionState, showToast]
  );

  const saveProfilePatch = useCallback(
    async (payload) => {
      const updated = await patchUserProfile(payload);
      setProfile(updated);
      return updated;
    },
    []
  );

  const addToCart = useCallback(
    async ({ dishId, restaurantId, quantity = 1, dishName }) => {
      setCartLoading(true);
      try {
        const updated = await addCartItem({
          dish_id: dishId,
          restaurant_id: restaurantId,
          quantity,
        });
        setCart(updated);
        showToast(
          "Added to Cart",
          `${dishName || "Dish"} added (${updated.total_quantity} item${
            updated.total_quantity === 1 ? "" : "s"
          } in cart).`,
          "success"
        );
        return { ok: true, cart: updated };
      } catch (err) {
        const norm = normalizeApiError(err);
        showToast(
          norm.status === 409 ? "Cart Conflict" : "Could not add item",
          norm.message,
          "warn"
        );
        return { ok: false, error: norm.message, status: norm.status };
      } finally {
        setCartLoading(false);
      }
    },
    [showToast]
  );

  const updateCartItem = useCallback(
    async (dishId, nextQuantity) => {
      if (nextQuantity <= 0) {
        setCartLoading(true);
        try {
          const updated = await removeCartItemApi(dishId);
          setCart(updated);
          return updated;
        } catch (err) {
          const norm = normalizeApiError(err);
          showToast("Remove failed", norm.message, "warn");
          return null;
        } finally {
          setCartLoading(false);
        }
      }
      setCartLoading(true);
      try {
        const updated = await updateCartItemQuantity(dishId, { quantity: nextQuantity });
        setCart(updated);
        return updated;
      } catch (err) {
        const norm = normalizeApiError(err);
        showToast("Update failed", norm.message, "warn");
        return null;
      } finally {
        setCartLoading(false);
      }
    },
    [showToast]
  );

  const removeCartItem = useCallback(
    async (dishId) => {
      setCartLoading(true);
      try {
        const updated = await removeCartItemApi(dishId);
        setCart(updated);
        showToast("Item removed", "Cart totals recalculated.", "info");
        return updated;
      } catch (err) {
        const norm = normalizeApiError(err);
        showToast("Remove failed", norm.message, "warn");
        return null;
      } finally {
        setCartLoading(false);
      }
    },
    [showToast]
  );

  const clearCart = useCallback(async () => {
    setCartLoading(true);
    try {
      const updated = await clearCartApi();
      setCart(updated);
      showToast("Cart cleared", "All items removed from your backend cart.", "info");
      return updated;
    } catch (err) {
      const norm = normalizeApiError(err);
      showToast("Clear cart failed", norm.message, "warn");
      return null;
    } finally {
      setCartLoading(false);
    }
  }, [showToast]);

  const totalCount = cart?.total_quantity ?? 0;
  const subtotal = cart?.subtotal ?? 0;
  const deliveryFee = cart?.delivery_fee ?? 0;
  const grandTotal = cart?.grand_total ?? 0;

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      authLoading,
      profile,
      cart,
      cartItems: cart?.items ?? [],
      cartLoading,
      totalCount,
      subtotal,
      deliveryFee,
      grandTotal,
      login,
      register,
      logout,
      refreshProfile,
      saveProfilePatch,
      refreshCart,
      addToCart,
      updateCartItem,
      removeCartItem,
      clearCart,
      favorites,
      toggleFavorite,
      theme,
      toggleTheme,
      toasts,
      showToast,
      dismissToast,
    }),
    [
      user,
      authLoading,
      profile,
      cart,
      cartLoading,
      totalCount,
      subtotal,
      deliveryFee,
      grandTotal,
      login,
      register,
      logout,
      refreshProfile,
      saveProfilePatch,
      refreshCart,
      addToCart,
      updateCartItem,
      removeCartItem,
      clearCart,
      favorites,
      toggleFavorite,
      theme,
      toggleTheme,
      toasts,
      showToast,
      dismissToast,
    ]
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside AppProvider.");
  }
  return ctx;
}
