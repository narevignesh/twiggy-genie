import api, { streamSseRequest } from "./api";

export async function previewOrder(payload = {}) {
  const { data } = await api.post("/api/orders/preview", payload);
  return data;
}

export async function placeOrder(payload) {
  const { data } = await api.post("/api/orders", payload);
  return data;
}

export async function listOrders(params = {}) {
  const { data } = await api.get("/api/orders", { params });
  return data;
}

export async function getOrderById(orderId) {
  const { data } = await api.get(`/api/orders/${orderId}`);
  return data;
}

export async function getOrderTracking(orderId) {
  const { data } = await api.get(`/api/orders/${orderId}/tracking`);
  return data;
}

export async function updateOrderStatus(orderId, payload) {
  const { data } = await api.patch(`/api/orders/${orderId}/status`, payload);
  return data;
}

export async function cancelOrder(orderId, payload = {}) {
  const { data } = await api.post(`/api/orders/${orderId}/cancel`, payload);
  return data;
}

export async function streamOrderTracking(orderId, onEvent, signal) {
  return streamSseRequest(
    `/api/orders/${orderId}/stream`,
    { method: "GET", signal },
    onEvent
  );
}
