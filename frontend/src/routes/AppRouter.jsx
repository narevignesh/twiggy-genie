import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useApp } from "../context/AppContext";
import Welcome from "../pages/Welcome";
import Login from "../pages/Login";
import Register from "../pages/Register";
import Home from "../pages/Home";
import RestaurantDetails from "../pages/RestaurantDetails";
import Menu from "../pages/Menu";
import Cart from "../pages/Cart";
import OrderPreview from "../pages/OrderPreview";
import Orders from "../pages/Orders";
import OrderTracking from "../pages/OrderTracking";
import AIChat from "../pages/AIChat";
import Profile from "../pages/Profile";

function SessionLoader() {
  return (
    <div
      className="tg-app-shell d-flex align-items-center justify-content-center"
      style={{ minHeight: "100vh" }}
    >
      <div className="tg-glass-card p-4 text-center">
        <div className="spinner-border text-warning mb-2" role="status" />
        <div className="small tg-text-lavender">Restoring your Twiggy Genie session...</div>
      </div>
    </div>
  );
}

function ProtectedRoute({ children }) {
  const { isAuthenticated, authLoading } = useApp();
  const location = useLocation();

  if (authLoading) return <SessionLoader />;
  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
}

function PublicAuthRoute({ children }) {
  const { isAuthenticated, authLoading } = useApp();
  if (authLoading) return <SessionLoader />;
  if (isAuthenticated) {
    return <Navigate to="/home" replace />;
  }
  return children;
}

export function AppRouter() {
  return (
    <Routes>
      <Route path="/" element={<Welcome />} />
      <Route
        path="/login"
        element={
          <PublicAuthRoute>
            <Login />
          </PublicAuthRoute>
        }
      />
      <Route
        path="/register"
        element={
          <PublicAuthRoute>
            <Register />
          </PublicAuthRoute>
        }
      />
      <Route
        path="/home"
        element={
          <ProtectedRoute>
            <Home />
          </ProtectedRoute>
        }
      />
      <Route
        path="/restaurants/:restaurantId"
        element={
          <ProtectedRoute>
            <RestaurantDetails />
          </ProtectedRoute>
        }
      />
      <Route
        path="/menu"
        element={
          <ProtectedRoute>
            <Menu />
          </ProtectedRoute>
        }
      />
      <Route
        path="/cart"
        element={
          <ProtectedRoute>
            <Cart />
          </ProtectedRoute>
        }
      />
      <Route
        path="/order-preview"
        element={
          <ProtectedRoute>
            <OrderPreview />
          </ProtectedRoute>
        }
      />
      <Route
        path="/orders"
        element={
          <ProtectedRoute>
            <Orders />
          </ProtectedRoute>
        }
      />
      <Route
        path="/orders/:orderId/tracking"
        element={
          <ProtectedRoute>
            <OrderTracking />
          </ProtectedRoute>
        }
      />
      <Route
        path="/ai-chat"
        element={
          <ProtectedRoute>
            <AIChat />
          </ProtectedRoute>
        }
      />
      <Route
        path="/profile"
        element={
          <ProtectedRoute>
            <Profile />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
