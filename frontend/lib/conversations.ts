import type { Conversation, SavedTurn } from "../types/voice";

async function request(path: string, options?: RequestInit) {
  const response = await fetch(`/api/conversations${path}`, { cache: "no-store", ...options });
  if (!response.ok) throw new Error("Could not access saved conversations. Check the local API.");
  return response;
}

export async function listConversations(signal: AbortSignal): Promise<Pick<Conversation, "id" | "title">[]> {
  return (await request("", { signal })).json();
}

export async function readConversation(id: string, signal: AbortSignal): Promise<SavedTurn[]> {
  return (await request(`/${id}`, { signal })).json();
}

export async function createConversation(signal: AbortSignal): Promise<string> {
  const { id } = await (await request("", { method: "POST", signal })).json();
  return id;
}

export async function deleteConversation(id: string) {
  const response = await fetch(`/api/conversations/${id}`, { method: "DELETE" });
  if (!response.ok && response.status !== 404) throw new Error("Could not delete the saved conversation.");
}
