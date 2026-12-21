import api from "./api";

export async function listRestaurants(params = {}) {
  const { data } = await api.get("/api/restaurants", { params });
  return data;
}

export async function getRestaurantById(restaurantId, params = {}) {
  const { data } = await api.get(`/api/restaurants/${restaurantId}`, { params });
  return data;
}

export async function getRestaurantAvailability(restaurantId, params = {}) {
  const { data } = await api.get(
    `/api/restaurants/${restaurantId}/availability`,
    { params }
  );
  return data;
}
