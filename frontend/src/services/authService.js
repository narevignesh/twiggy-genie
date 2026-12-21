import api from "./api";

export async function registerUser(payload) {
  const { data } = await api.post("/api/auth/register", payload);
  return data;
}

export async function loginUser(payload) {
  const { data } = await api.post("/api/auth/login", payload);
  return data;
}

export async function fetchCurrentUser() {
  const { data } = await api.get("/api/auth/me");
  return data;
}

export async function fetchUserProfile() {
  const { data } = await api.get("/api/profile");
  return data;
}

export async function updateUserProfile(payload) {
  const { data } = await api.put("/api/profile", payload);
  return data;
}

export async function patchUserProfile(payload) {
  const { data } = await api.patch("/api/profile", payload);
  return data;
}
