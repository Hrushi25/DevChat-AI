"use client";

import { useEffect, useRef, useState } from "react";
import type { BackendMessage, ChatMessage, SavedChat } from "@/types/chat";
import { backendMessageToChatMessage } from "@/types/chat";
import UsageCard from "@/components/UsageCard";
import type { AddToast } from "@/components/Toast";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

interface ChatSidebarProps {
  activeChatId: string | null;
  onNewChat: () => void;
  onSelectChat: (chatId: string, messages: ChatMessage[]) => void | Promise<void>;
  refreshKey: number;
  onToast: AddToast;
  onChatDeleted?: (chatId: string) => void;
}

// ── Inline SVG icons ───────────────────────────────────────────────────────────

function PencilIcon(): React.ReactElement {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor">
      <path d="M12.854.146a.5.5 0 0 0-.707 0L10.5 1.793 14.207 5.5l1.647-1.646a.5.5 0 0 0 0-.708zm.172 4.95L9.319 8.813A2 2 0 0 0 8.586 10H7v-1.586a2 2 0 0 0 .354-.732l3.717-3.707zM6 10.5V12h1.5l5.854-5.854-1.5-1.5zM1 13.5A1.5 1.5 0 0 0 2.5 15h11a1.5 1.5 0 0 0 1.5-1.5v-6a.5.5 0 0 0-1 0v6a.5.5 0 0 1-.5.5h-11a.5.5 0 0 1-.5-.5v-11a.5.5 0 0 1 .5-.5H9a.5.5 0 0 0 0-1H2.5A1.5 1.5 0 0 0 1 2.5z" />
    </svg>
  );
}

function TrashIcon(): React.ReactElement {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor">
      <path d="M5.5 5.5A.5.5 0 0 1 6 6v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5m2.5 0a.5.5 0 0 1 .5.5v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5m3 .5a.5.5 0 0 0-1 0v6a.5.5 0 0 0 1 0z" />
      <path d="M14.5 3a1 1 0 0 1-1 1H13v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4h-.5a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1H6a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1h3.5a1 1 0 0 1 1 1zM4.118 4 4 4.059V13a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1V4.059L11.882 4zM2.5 3h11V2h-11z" />
    </svg>
  );
}

// ── Component ──────────────────────────────────────────────────────────────────

export default function ChatSidebar({
  activeChatId,
  onNewChat,
  onSelectChat,
  refreshKey,
  onToast,
  onChatDeleted,
}: ChatSidebarProps): React.ReactElement {
  const [chats, setChats] = useState<SavedChat[]>([]);
  const [loading, setLoading] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const renameInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    async function fetchChats(): Promise<void> {
      setLoading(true);
      try {
        const res = await fetch(`${API}/api/chats`);
        if (!res.ok) return;
        const data = (await res.json()) as { chats: SavedChat[] };
        setChats(data.chats);
      } catch {
        // sidebar is non-critical — silently ignore
      } finally {
        setLoading(false);
      }
    }
    fetchChats();
  }, [refreshKey]);

  useEffect(() => {
    if (editingId) renameInputRef.current?.focus();
  }, [editingId]);

  async function handleSelectChat(chatId: string): Promise<void> {
    try {
      const res = await fetch(`${API}/api/chats/${chatId}/messages`);
      if (!res.ok) return;
      const data = (await res.json()) as { chat_id: string; messages: BackendMessage[] };
      const messages = data.messages
        .filter((m) => m.role !== "system")
        .map(backendMessageToChatMessage);
      onSelectChat(chatId, messages);
    } catch {
      // silently fail
    }
  }

  function startRename(id: string, title: string | null): void {
    setDeletingId(null);
    setEditingId(id);
    setRenameValue(title ?? "");
  }

  async function commitRename(): Promise<void> {
    if (!editingId) return;
    const trimmed = renameValue.trim();
    setEditingId(null);
    if (!trimmed) return;
    try {
      const res = await fetch(`${API}/api/chats/${editingId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: trimmed }),
      });
      if (res.ok) {
        setChats((prev) => prev.map((c) => (c.id === editingId ? { ...c, title: trimmed } : c)));
      } else {
        onToast("Failed to rename chat", "error");
      }
    } catch {
      onToast("Failed to rename chat", "error");
    }
  }

  async function confirmDelete(): Promise<void> {
    if (!deletingId) return;
    const id = deletingId;
    setDeletingId(null);
    try {
      const res = await fetch(`${API}/api/chats/${id}`, { method: "DELETE" });
      if (res.ok) {
        setChats((prev) => prev.filter((c) => c.id !== id));
        onChatDeleted?.(id);
        onToast("Chat deleted", "success");
      } else {
        onToast("Failed to delete chat", "error");
      }
    } catch {
      onToast("Failed to delete chat", "error");
    }
  }

  return (
    <aside className="flex flex-col w-56 shrink-0 border-r border-neutral-200 dark:border-neutral-800 h-screen sticky top-0">
      <div className="px-4 pt-4 pb-3 border-b border-neutral-200 dark:border-neutral-800 space-y-3">
        <span className="block text-base font-semibold text-neutral-900 dark:text-white tracking-tight">
          Devtalk AI
        </span>
        <button
          type="button"
          onClick={onNewChat}
          className="w-full rounded-lg border border-neutral-200 dark:border-neutral-700 px-3 py-2 text-sm font-medium text-neutral-700 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors text-left"
        >
          + New Chat
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto p-2 space-y-0.5 min-h-0">
        {loading && (
          <div className="space-y-1.5 px-1 pt-2">
            {[1, 2, 3, 4].map((n) => (
              <div
                key={n}
                className="h-8 rounded-md bg-neutral-100 dark:bg-neutral-800 animate-pulse"
              />
            ))}
          </div>
        )}

        {!loading && chats.length === 0 && (
          <p className="text-xs text-neutral-400 dark:text-neutral-500 text-center py-6">
            No saved chats
          </p>
        )}

        {!loading &&
          chats.map((chat) => (
            <div key={chat.id} className="group relative">
              {editingId === chat.id ? (
                <div className="flex items-center gap-1 px-2 py-1.5 rounded-md bg-neutral-100 dark:bg-neutral-800">
                  <input
                    ref={renameInputRef}
                    value={renameValue}
                    onChange={(e) => setRenameValue(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") commitRename();
                      if (e.key === "Escape") setEditingId(null);
                    }}
                    onBlur={commitRename}
                    className="flex-1 text-xs bg-transparent outline-none text-neutral-800 dark:text-neutral-200 min-w-0"
                  />
                </div>
              ) : deletingId === chat.id ? (
                <div className="px-2 py-1.5 rounded-md bg-red-50 dark:bg-red-950 border border-red-200 dark:border-red-800">
                  <p className="text-xs text-red-700 dark:text-red-300 truncate mb-1.5">
                    Delete &ldquo;{chat.title ?? "Untitled"}&rdquo;?
                  </p>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={confirmDelete}
                      className="text-xs font-medium text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-200"
                    >
                      Delete
                    </button>
                    <span className="text-neutral-300 dark:text-neutral-600">·</span>
                    <button
                      type="button"
                      onClick={() => setDeletingId(null)}
                      className="text-xs text-neutral-500 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-200"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex items-center rounded-md overflow-hidden">
                  <button
                    type="button"
                    onClick={() => handleSelectChat(chat.id)}
                    className={`flex-1 px-3 py-2 text-xs text-left truncate transition-colors min-w-0 ${
                      chat.id === activeChatId
                        ? "bg-neutral-900 dark:bg-white text-white dark:text-neutral-900"
                        : "text-neutral-600 dark:text-neutral-400 hover:bg-neutral-100 dark:hover:bg-neutral-800"
                    }`}
                  >
                    {chat.title ?? "Untitled"}
                  </button>
                  <div
                    className={`flex shrink-0 opacity-0 group-hover:opacity-100 transition-opacity pr-1 gap-0.5 ${
                      chat.id === activeChatId ? "text-neutral-300" : "text-neutral-400"
                    }`}
                  >
                    <button
                      type="button"
                      title="Rename"
                      onClick={(e) => { e.stopPropagation(); startRename(chat.id, chat.title); }}
                      className="p-1 rounded hover:bg-neutral-200 dark:hover:bg-neutral-700 hover:text-neutral-700 dark:hover:text-neutral-200 transition-colors"
                    >
                      <PencilIcon />
                    </button>
                    <button
                      type="button"
                      title="Delete"
                      onClick={(e) => {
                        e.stopPropagation();
                        setEditingId(null);
                        setDeletingId(chat.id);
                      }}
                      className="p-1 rounded hover:bg-red-100 dark:hover:bg-red-900 hover:text-red-500 transition-colors"
                    >
                      <TrashIcon />
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
      </nav>

      <UsageCard />
    </aside>
  );
}
