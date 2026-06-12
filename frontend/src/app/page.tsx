"use client";

import { useState } from "react";
import Chat from "@/components/Chat";
import ChatSidebar from "@/components/ChatSidebar";
import { ToastContainer, useToast } from "@/components/Toast";
import type { ChatFile, ChatMessage } from "@/types/chat";
import type { FileMetadata } from "@/components/FileUpload";

const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export default function Home(): React.ReactElement {
  const [chatId, setChatId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sidebarRefreshKey, setSidebarRefreshKey] = useState(0);
  const [uploadedFile, setUploadedFile] = useState<FileMetadata | null>(null);
  const [chatFiles, setChatFiles] = useState<ChatFile[]>([]);
  const { toasts, addToast, removeToast } = useToast();

  function handleNewChat(): void {
    setChatId(null);
    setMessages([]);
    setUploadedFile(null);
    setChatFiles([]);
    setSidebarRefreshKey((k) => k + 1);
  }

  async function handleSelectChat(id: string, loadedMessages: ChatMessage[]): Promise<void> {
    setChatId(id);
    setMessages(loadedMessages);
    setUploadedFile(null);
    try {
      const res = await fetch(`${API}/api/chats/${id}/files`);
      if (res.ok) {
        const data = (await res.json()) as { files: ChatFile[] };
        setChatFiles(data.files ?? []);
      } else {
        setChatFiles([]);
      }
    } catch {
      setChatFiles([]);
    }
  }

  async function handleRemoveChatFile(fileId: string): Promise<void> {
    try {
      await fetch(`${API}/api/files/${fileId}`, { method: "DELETE" });
    } catch {
      // still remove from UI even if backend call fails
    }
    setChatFiles((prev) => prev.filter((f) => f.id !== fileId));
    if (uploadedFile?.file_id === fileId) setUploadedFile(null);
  }

  function handleChatDeleted(deletedId: string): void {
    if (chatId === deletedId) {
      setChatId(null);
      setMessages([]);
      setChatFiles([]);
      setUploadedFile(null);
    }
  }

  return (
    <div className="h-screen overflow-hidden flex bg-background text-foreground">
      <ChatSidebar
        activeChatId={chatId}
        onNewChat={handleNewChat}
        onSelectChat={handleSelectChat}
        refreshKey={sidebarRefreshKey}
        onToast={addToast}
        onChatDeleted={handleChatDeleted}
      />

      <main className="flex-1 flex flex-col overflow-hidden">
        <Chat
          chatId={chatId}
          setChatId={setChatId}
          messages={messages}
          setMessages={setMessages}
          onChatSaved={() => setSidebarRefreshKey((k) => k + 1)}
          uploadedFile={uploadedFile}
          onUploadedFileChange={setUploadedFile}
          chatFiles={chatFiles}
          onRemoveChatFile={handleRemoveChatFile}
          onToast={addToast}
        />
      </main>

      <ToastContainer toasts={toasts} onRemove={removeToast} />
    </div>
  );
}
