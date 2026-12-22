import api, { streamSseRequest } from "./api";

export async function chatWithAgent(payload) {
  const { data } = await api.post("/api/agent/chat", payload);
  return data;
}

export async function streamChatWithAgent(payload, onEvent, signal) {
  return streamSseRequest(
    "/api/agent/chat/stream",
    { method: "POST", body: payload, signal },
    onEvent
  );
}

export async function listAgentSessions() {
  const { data } = await api.get("/api/agent/sessions");
  return data;
}

export async function getAgentSession(sessionId) {
  const { data } = await api.get(`/api/agent/sessions/${sessionId}`);
  return data;
}

export async function deleteAgentSession(sessionId) {
  await api.delete(`/api/agent/sessions/${sessionId}`);
}
