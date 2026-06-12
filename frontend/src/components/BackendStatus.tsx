"use client";

import { useEffect, useState } from "react";

type Status = "loading" | "healthy" | "error";

export default function BackendStatus() {
  const [status, setStatus] = useState<Status>("loading");

  useEffect(() => {
    const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL;

    fetch(`${apiUrl}/health`)
      .then((res) => {
        if (!res.ok) throw new Error("unhealthy");
        return res.json() as Promise<{ status: string }>;
      })
      .then((data) => {
        setStatus(data.status === "healthy" ? "healthy" : "error");
      })
      .catch(() => setStatus("error"));
  }, []);

  const label: Record<Status, string> = {
    loading: "Checking backend...",
    healthy: "Backend connected: healthy",
    error: "Backend disconnected",
  };

  const dot: Record<Status, string> = {
    loading: "bg-neutral-400 animate-pulse",
    healthy: "bg-green-500",
    error: "bg-red-500",
  };

  return (
    <div className="flex items-center justify-center gap-2 text-sm text-neutral-500 dark:text-neutral-400">
      <span className={`h-2 w-2 rounded-full flex-shrink-0 ${dot[status]}`} />
      {label[status]}
    </div>
  );
}
