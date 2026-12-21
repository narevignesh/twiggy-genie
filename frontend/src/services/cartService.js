import api from "./api";

export async function getCart() {
  const { data } = await api.get("/api/cart");
  return data;
}

export async function addCartItem(payload) {
  const { data } = await api.post("/api/cart/items", payload);
  return data;
}

export async function updateCartItemQuantity(dishId, payload) {
  const { data } = await api.patch(`/api/cart/items/${dishId}`, payload);
  return data;
}

export async function removeCartItem(dishId) {
  const { data } = await api.delete(`/api/cart/items/${dishId}`);
  return data;
}

export async function clearCart() {
  const { data } = await api.delete("/api/cart");
  return data;
}
