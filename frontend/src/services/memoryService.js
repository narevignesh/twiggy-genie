import api from "./api";

export async function getMemory() {
  const { data } = await api.get("/api/memory");
  return data;
}

export async function patchMemory(payload) {
  const { data } = await api.patch("/api/memory", payload);
  return data;
}

export async function clearMemory() {
  const { data } = await api.delete("/api/memory");
  return data;
}
