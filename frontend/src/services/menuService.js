import api from "./api";

export async function getRestaurantMenu(restaurantId, params = {}) {
  const { data } = await api.get(`/api/restaurants/${restaurantId}/menu`, {
    params,
  });
  return data;
}

export async function getDishById(dishId, params = {}) {
  const { data } = await api.get(`/api/dishes/${dishId}`, { params });
  return data;
}
