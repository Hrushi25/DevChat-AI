"use client";

import type { Dispatch, SetStateAction } from "react";
import { useRef, useState } from "react";
import type { ChatFile, ChatMessage, ProviderName, RagInfo, SourceItem, UsageInfo } from "@/types/chat";
import FileUpload, { type FileMetadata } from "@/components/FileUpload";
import GitHubPanel from "@/components/GitHubPanel";
import MarkdownRenderer from "@/components/MarkdownRenderer";
import type { AddToast } from "@/components/Toast";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

// ── SSE types ──────────────────────────────────────────────────────────────────

interface SseEvent {
  type: "text-delta" | "finish" | "error";
  content?: string;
  usage?: UsageInfo;
  message?: string;
  chat_id?: string | null;
  rag?: RagInfo;
  sources?: SourceItem[];
  tools_used?: string[];
}

// ── Component props ────────────────────────────────────────────────────────────

interface ChatProps {
  chatId: string | null;
  setChatId: Dispatch<SetStateAction<string | null>>;
  messages: ChatMessage[];
  setMessages: Dispatch<SetStateAction<ChatMessage[]>>;
  onChatSaved?: () => void;
  uploadedFile: FileMetadata | null;
  onUploadedFileChange: (file: FileMetadata | null) => void;
  chatFiles: ChatFile[];
  onRemoveChatFile: (fileId: string) => Promise<void>;
  onToast: AddToast;
}

// ── Helpers ────────────────────────────────────────────────────────────────────

function parseSseLine(line: string): SseEvent | null {
  if (!line.startsWith("data: ")) return null;
  try { return JSON.parse(line.slice(6)) as SseEvent; } catch { return null; }
}

function formatCost(cost: number): string { return `$${cost.toFixed(4)}`; }
function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function makeMessage(role: ChatMessage["role"], content = "", status?: ChatMessage["status"]): ChatMessage {
  return { id: crypto.randomUUID(), role, content, createdAt: new Date().toISOString(), status };
}

async function extractErrorMessage(res: Response): Promise<string> {
  const text = await res.text().catch(() => "");
  if (res.status === 429) {
    try {
      const d = JSON.parse(text) as { detail?: { message?: string } };
      return d.detail?.message ?? "Rate limit exceeded. Please try again later.";
    } catch { return "Rate limit exceeded. Please try again later."; }
  }
  return text || `Request failed (${res.status})`;
}

// ── Main component ─────────────────────────────────────────────────────────────

export default function Chat({
  chatId,
  setChatId,
  messages,
  setMessages,
  onChatSaved,
  uploadedFile,
  onUploadedFileChange,
  chatFiles,
  onRemoveChatFile,
  onToast,
}: ChatProps): React.ReactElement {
  const [input, setInput] = useState("");
  const [provider] = useState<ProviderName>("gemini");
  const abortRef = useRef<AbortController | null>(null);

  const isSending =
    messages.length > 0 && messages[messages.length - 1].status === "streaming";

  function updateLast(updater: (msg: ChatMessage) => ChatMessage): void {
    setMessages((prev) => [...prev.slice(0, -1), updater(prev[prev.length - 1])]);
  }

  function handleSseEvent(event: SseEvent): void {
    if (event.type === "text-delta" && event.content) {
      updateLast((msg) => ({ ...msg, content: msg.content + event.content }));
    } else if (event.type === "finish") {
      if (event.chat_id) {
        setChatId((prev) => {
          if (!prev) onChatSaved?.();
          return event.chat_id!;
        });
      }
      updateLast((msg) => ({
        ...msg,
        status: "complete",
        usage: event.usage,
        ragInfo: event.rag,
        sources: event.sources,
        toolsUsed: event.tools_used?.length ? event.tools_used : undefined,
      }));
    } else if (event.type === "error") {
      updateLast((msg) => ({ ...msg, status: "error", content: event.message ?? "Something went wrong." }));
    }
  }

  async function readStream(reader: ReadableStreamDefaultReader<Uint8Array>): Promise<void> {
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split("\n\n");
      buffer = parts.pop() ?? "";
      for (const part of parts) {
        for (const line of part.split("\n")) {
          const event = parseSseLine(line.trim());
          if (event) handleSseEvent(event);
        }
      }
    }
  }

  async function sendMessage(
    text: string,
    messagesPayload: Array<{ role: string; content: string }>,
  ): Promise<void> {
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      const res = await fetch(`${API}/api/chat/stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: controller.signal,
        body: JSON.stringify({
          message: text,
          provider,
          messages: messagesPayload,
          chat_id: chatId,
          ...(uploadedFile?.file_id ? { file_id: uploadedFile.file_id, rag_top_k: 4 } : {}),
          ...(uploadedFile
            ? { file_context: { filename: uploadedFile.filename, content: uploadedFile.content } }
            : {}),
        }),
      });
      if (!res.ok || !res.body) {
        throw new Error(await extractErrorMessage(res));
      }
      await readStream(res.body.getReader());
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        updateLast((msg) => ({ ...msg, status: "complete" }));
        return;
      }
      const message = err instanceof Error ? err.message : "Failed to send. Check the provider is configured.";
      updateLast((msg) => ({ ...msg, status: "error", content: message }));
    } finally {
      abortRef.current = null;
    }
  }

  function handleStop(): void {
    abortRef.current?.abort();
  }

  async function handleSubmit(e: { preventDefault(): void }): Promise<void> {
    e.preventDefault();
    const text = input.trim();
    if (!text || isSending) return;
    const history = messages
      .filter((m) => m.status === "complete" && m.content.trim())
      .slice(-9)
      .map(({ role, content }) => ({ role, content }));
    setMessages((prev) => [...prev, makeMessage("user", text, "complete"), makeMessage("assistant", "", "streaming")]);
    setInput("");
    await sendMessage(text, [...history, { role: "user", content: text }]);
  }

  async function handleRegenerate(): Promise<void> {
    if (isSending) return;
    const lastUserIdx = messages.map((m, i) => ({ m, i })).filter(({ m }) => m.role === "user").pop()?.i;
    if (lastUserIdx === undefined) return;
    const text = messages[lastUserIdx].content;
    const history = messages
      .slice(0, lastUserIdx)
      .filter((m) => m.status === "complete" && m.content.trim())
      .slice(-9)
      .map(({ role, content }) => ({ role, content }));
    setMessages((prev) => {
      const trimmed = prev[prev.length - 1]?.role === "assistant" ? prev.slice(0, -1) : prev;
      return [...trimmed, makeMessage("assistant", "", "streaming")];
    });
    await sendMessage(text, [...history, { role: "user", content: text }]);
  }

  async function handleRemoveFile(fileId: string): Promise<void> {
    try {
      await onRemoveChatFile(fileId);
      onToast("File removed", "success");
    } catch {
      onToast("Failed to remove file", "error");
    }
  }

  const hasContext = !!uploadedFile || chatFiles.length > 0;

  return (
    <div className="flex flex-col h-full">
      {/* ── Top header ──────────────────────────────────────────────────────── */}
      <div className="shrink-0 flex items-center justify-between px-4 sm:px-6 py-3 border-b border-neutral-200 dark:border-neutral-800">
        <span className="text-sm font-semibold text-neutral-800 dark:text-neutral-200">
          {chatId ? "Chat" : "New Chat"}
        </span>
        <span className="rounded-full px-2.5 py-0.5 text-xs font-medium bg-neutral-100 dark:bg-neutral-800 text-neutral-500 dark:text-neutral-400">
          Gemini
        </span>
      </div>

      {/* ── Message list ────────────────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-6">
        {messages.length === 0 ? (
          <div className="flex items-center justify-center h-full min-h-50">
            <p className="text-base text-neutral-400 dark:text-neutral-500 text-center max-w-sm">
              How can I help with your code or documents?
            </p>
          </div>
        ) : (
          <div className="space-y-6 max-w-3xl mx-auto">
            {messages.map((msg, msgIndex) => (
              <div
                key={msg.id}
                className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}
              >
                {msg.role === "user" ? (
                  <span className="max-w-[75%] rounded-2xl px-4 py-2.5 text-sm bg-neutral-900 dark:bg-white text-white dark:text-neutral-900 leading-relaxed">
                    {msg.content}
                  </span>
                ) : (
                  <div
                    className={`w-full rounded-2xl px-4 py-3 text-sm ${
                      msg.status === "error"
                        ? "bg-red-50 dark:bg-red-950 text-red-600 dark:text-red-400"
                        : "bg-neutral-100 dark:bg-neutral-800 text-neutral-800 dark:text-neutral-100"
                    }`}
                  >
                    {msg.status === "error" ? (
                      msg.content
                    ) : (
                      <>
                        <MarkdownRenderer content={msg.content} />
                        {msg.status === "streaming" && (
                          <span className="inline-block w-0.5 h-3.5 bg-neutral-500 align-middle animate-pulse ml-0.5" />
                        )}
                      </>
                    )}
                  </div>
                )}

                {/* Usage / RAG / tools metadata */}
                {msg.role === "assistant" && msg.usage && (
                  <div className="mt-1.5 text-xs text-neutral-400 dark:text-neutral-500 space-y-0.5 px-1">
                    <p>{msg.usage.provider} · {msg.usage.model} · {msg.usage.input_tokens}↑ {msg.usage.output_tokens}↓ · {formatCost(msg.usage.estimated_cost)}</p>
                    {msg.ragInfo?.used && (
                      <p>RAG · {msg.ragInfo.mode ?? "keyword"} · {msg.ragInfo.chunk_count} chunk{msg.ragInfo.chunk_count !== 1 ? "s" : ""}</p>
                    )}
                    {msg.toolsUsed && msg.toolsUsed.length > 0 && (
                      <p>Tools: {msg.toolsUsed.join(", ")}</p>
                    )}
                  </div>
                )}

                {/* Sources */}
                {msg.role === "assistant" && msg.sources && msg.sources.length > 0 && (
                  <div className="mt-2 w-full space-y-1">
                    <p className="text-xs font-medium text-neutral-500 dark:text-neutral-400 px-1">Sources</p>
                    {msg.sources.map((src, i) => (
                      <div
                        key={src.chunk_id || i}
                        className="rounded-lg border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-900 px-3 py-2 space-y-0.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-medium text-neutral-700 dark:text-neutral-300 truncate">
                            {src.filename ?? "unknown"} · chunk {src.chunk_index}
                          </span>
                          {src.similarity != null && (
                            <span className="text-xs text-neutral-400 dark:text-neutral-500 shrink-0">
                              {(src.similarity * 100).toFixed(0)}%
                            </span>
                          )}
                        </div>
                        {src.preview && (
                          <p className="text-xs text-neutral-500 dark:text-neutral-400 line-clamp-2">{src.preview}</p>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {/* Regenerate button */}
                {msg.role === "assistant" &&
                  msg.status === "complete" &&
                  !isSending &&
                  msgIndex === messages.length - 1 && (
                    <button
                      type="button"
                      onClick={handleRegenerate}
                      className="mt-1.5 px-1 text-xs text-neutral-400 dark:text-neutral-500 hover:text-neutral-600 dark:hover:text-neutral-300 transition-colors flex items-center gap-1"
                    >
                      ↺ Regenerate
                    </button>
                  )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* ── Bottom composer ──────────────────────────────────────────────────── */}
      <div className="shrink-0 border-t border-neutral-200 dark:border-neutral-800 px-4 sm:px-8 py-4 space-y-3">
        {/* Context: persisted chat files */}
        {chatFiles.length > 0 && (
          <div className="space-y-1.5">
            {chatFiles.map((f) => (
              <div
                key={f.id}
                className="flex items-center justify-between gap-2 rounded-lg border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-900 px-3 py-2"
              >
                <div className="min-w-0 flex items-center gap-2">
                  <span className="text-xs text-neutral-400">📄</span>
                  <div className="min-w-0">
                    <p className="text-xs font-medium text-neutral-700 dark:text-neutral-300 truncate">{f.filename}</p>
                    <p className="text-xs text-neutral-400 dark:text-neutral-500">{formatBytes(f.size_bytes)} · {f.line_count} lines</p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleRemoveFile(f.id)}
                  className="text-xs text-neutral-400 hover:text-red-500 transition-colors shrink-0"
                >
                  Remove
                </button>
              </div>
            ))}
          </div>
        )}

        {/* File upload and GitHub panel */}
        <div className={`${hasContext ? "" : ""} space-y-2`}>
          <FileUpload uploadedFile={uploadedFile} onFileChange={onUploadedFileChange} />
          <GitHubPanel onFileImported={onUploadedFileChange} chatId={chatId} />
        </div>

        {/* Input form */}
        <form onSubmit={handleSubmit}>
          {uploadedFile && (
            <p className="text-xs text-emerald-600 dark:text-emerald-400 mb-2">
              {uploadedFile.source === "github" ? (
                <>Using GitHub: <span className="font-medium font-mono">{uploadedFile.source_owner}/{uploadedFile.source_repo}/{uploadedFile.source_path}</span></>
              ) : (
                <>Using file: <span className="font-medium">{uploadedFile.filename}</span></>
              )}
            </p>
          )}
          <div className="flex items-end gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void handleSubmit(e);
                }
              }}
              placeholder="Message Devtalk AI..."
              disabled={isSending}
              className="flex-1 rounded-xl border border-neutral-200 dark:border-neutral-700 bg-neutral-50 dark:bg-neutral-900 px-4 py-3 text-sm outline-none focus:ring-2 focus:ring-neutral-400 dark:focus:ring-neutral-500 disabled:opacity-60 transition-shadow"
            />
            {isSending ? (
              <button
                type="button"
                onClick={handleStop}
                className="rounded-xl border border-neutral-300 dark:border-neutral-600 text-neutral-700 dark:text-neutral-300 px-4 py-3 text-sm font-semibold hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors"
              >
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!input.trim()}
                className="rounded-xl bg-neutral-900 dark:bg-white text-white dark:text-neutral-900 px-5 py-3 text-sm font-semibold hover:opacity-80 transition-opacity disabled:opacity-30"
              >
                Send
              </button>
            )}
          </div>
        </form>
      </div>
    </div>
  );
}
