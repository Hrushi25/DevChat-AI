export type ProviderName = "local" | "gemini";

export interface UsageInfo {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  provider: string;
  model: string;
  estimated_cost: number;
}

export interface RagInfo {
  used: boolean;
  mode?: string;
  top_k: number;
  chunk_count: number;
}

export interface SourceItem {
  file_id: string;
  filename: string | null;
  chunk_id: string;
  chunk_index: number;
  similarity: number | null;
  preview: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  createdAt: string;
  status?: "streaming" | "complete" | "error";
  usage?: UsageInfo;
  ragInfo?: RagInfo;
  sources?: SourceItem[];
  toolsUsed?: string[];
}

/** A chat session row returned by GET /api/chats */
export interface SavedChat {
  id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

/** A message row returned by GET /api/chats/{id}/messages */
export interface BackendMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  provider: string | null;
  model: string | null;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_cost: number;
  created_at: string;
}

/** A file record returned by GET /api/chats/{id}/files */
export interface ChatFile {
  id: string;
  filename: string;
  size_bytes: number;
  line_count: number;
  char_count: number;
  preview: string | null;
  created_at: string;
}

/** Convert a persisted backend message into the local ChatMessage shape. */
export function backendMessageToChatMessage(msg: BackendMessage): ChatMessage {
  const role: ChatMessage["role"] =
    msg.role === "assistant" ? "assistant" : "user";
  const hasUsage = msg.role === "assistant" && msg.input_tokens > 0;
  return {
    id: msg.id,
    role,
    content: msg.content,
    createdAt: msg.created_at,
    status: "complete",
    usage: hasUsage
      ? {
          input_tokens: msg.input_tokens,
          output_tokens: msg.output_tokens,
          total_tokens: msg.total_tokens,
          provider: msg.provider ?? "unknown",
          model: msg.model ?? "unknown",
          estimated_cost: Number(msg.estimated_cost),
        }
      : undefined,
  };
}
