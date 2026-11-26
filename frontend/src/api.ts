import type {
  AnalyticsDashboard,
  ChatResponse,
  ConversationSummary,
  DocumentCategory,
  DocumentInfo,
  DocumentInsights,
  HealthResponse,
  LanguagePreference,
  TokenResponse,
} from "./types";

const API = "/api/v1";

function parseApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) =>
        typeof d === "object" && d && "msg" in d
          ? String((d as { msg: string }).msg)
          : String(d)
      )
      .join("; ");
  }
  return fallback;
}

function clearStoredAuth(): void {
  localStorage.removeItem("bhel_token");
  localStorage.removeItem("bhel_user");
  localStorage.removeItem("bhel_role");
}

function isTokenExpired(token: string): boolean {
  try {
    const payload = JSON.parse(atob(token.split(".")[1] || ""));
    if (!payload.exp) return false;
    return payload.exp * 1000 < Date.now() + 30_000;
  } catch {
    return true;
  }
}

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("bhel_token");
  if (!token) return {};
  if (isTokenExpired(token)) {
    clearStoredAuth();
    return {};
  }
  return { Authorization: `Bearer ${token}` };
}

export async function login(
  username: string,
  password: string
): Promise<TokenResponse> {
  const res = await fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new Error("Login failed");
  return res.json();
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API}/health`);
  return res.json();
}

export async function listDocuments(): Promise<DocumentInfo[]> {
  const res = await fetch(`${API}/documents`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Failed to load documents");
  return res.json();
}

export function documentFileUrl(documentId: string): string {
  return `${API}/documents/${documentId}/file`;
}

export async function uploadDocument(
  file: File,
  meta: {
    title?: string;
    category: DocumentCategory;
    department?: string;
    tags?: string;
  }
): Promise<DocumentInfo> {
  const form = new FormData();
  form.append("file", file);
  if (meta.title) form.append("title", meta.title);
  form.append("category", meta.category);
  if (meta.department) form.append("department", meta.department);
  if (meta.tags) form.append("tags", meta.tags);

  const res = await fetch(`${API}/documents/upload`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(parseApiError(err.detail, "Upload failed"));
  }
  return res.json();
}

export async function deleteDocument(id: string): Promise<void> {
  const res = await fetch(`${API}/documents/${id}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Delete failed");
}

export async function sendChat(
  message: string,
  opts?: {
    conversationId?: string;
    documentIds?: string[];
    category?: DocumentCategory;
    language?: LanguagePreference;
    inputMode?: "text" | "voice";
  }
): Promise<ChatResponse> {
  const res = await fetch(`${API}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({
      message,
      conversation_id: opts?.conversationId,
      document_ids: opts?.documentIds?.length ? opts.documentIds : undefined,
      category: opts?.category,
      language: opts?.language ?? "auto",
      input_mode: opts?.inputMode ?? "text",
    }),
  });
  if (!res.ok) throw new Error("Chat request failed");
  return res.json();
}

export async function streamChat(
  message: string,
  opts: {
    conversationId?: string;
    documentIds?: string[];
    category?: DocumentCategory;
    language?: LanguagePreference;
    inputMode?: "text" | "voice";
    onMeta: (meta: Record<string, unknown>) => void;
    onToken: (token: string) => void;
    onDone: () => void;
  }
): Promise<void> {
  const res = await fetch(`${API}/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...authHeaders() },
    body: JSON.stringify({
      message,
      conversation_id: opts.conversationId,
      document_ids: opts.documentIds?.length ? opts.documentIds : undefined,
      category: opts.category,
      language: opts.language ?? "auto",
      input_mode: opts.inputMode ?? "text",
    }),
  });
  if (!res.ok || !res.body) throw new Error("Stream failed");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    for (const line of lines) {
      if (!line.startsWith("data: ")) continue;
      const payload = JSON.parse(line.slice(6));
      if (payload.type === "meta") opts.onMeta(payload);
      if (payload.type === "token") opts.onToken(payload.content);
      if (payload.type === "done") opts.onDone();
    }
  }
}

export async function transcribeAudio(blob: Blob): Promise<{
  text: string;
  detected_language: string;
}> {
  const form = new FormData();
  form.append("audio", blob, "recording.webm");
  const res = await fetch(`${API}/voice/transcribe`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(parseApiError(err.detail, "Transcription failed"));
  }
  return res.json();
}

export async function fetchAnalytics(): Promise<AnalyticsDashboard> {
  const res = await fetch(`${API}/analytics`, { headers: authHeaders() });
  if (!res.ok) throw new Error("Analytics failed");
  return res.json();
}

export async function fetchInsights(): Promise<DocumentInsights[]> {
  const res = await fetch(`${API}/insights`, { headers: authHeaders() });
  if (!res.ok) return [];
  return res.json();
}

export async function fetchDocumentInsights(
  documentId: string
): Promise<DocumentInsights | null> {
  const res = await fetch(`${API}/insights/${documentId}`, {
    headers: authHeaders(),
  });
  if (!res.ok) return null;
  return res.json();
}

export async function listConversations(): Promise<ConversationSummary[]> {
  const res = await fetch(`${API}/conversations`, { headers: authHeaders() });
  if (!res.ok) return [];
  return res.json();
}

export async function createConversation(): Promise<ConversationSummary> {
  const res = await fetch(`${API}/conversations`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error("Failed to create chat");
  return res.json();
}
