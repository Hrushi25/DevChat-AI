"use client";

import { useRef, useState } from "react";

export interface FileMetadata {
  file_id: string | null;
  filename: string;
  content_type: string;
  size_bytes: number;
  line_count: number;
  char_count: number;
  chunk_count: number;
  preview: string;
  content: string;
  // Set when the file was imported from a GitHub repository.
  source?: "upload" | "github";
  source_owner?: string;
  source_repo?: string;
  source_branch?: string;
  source_path?: string;
}

interface FileUploadProps {
  uploadedFile: FileMetadata | null;
  onFileChange: (file: FileMetadata | null) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const ACCEPT = ".txt,.md,.py,.js,.ts,.tsx,.jsx,.json,.csv,.yaml,.yml";

export default function FileUpload({ uploadedFile, onFileChange }: FileUploadProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  async function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0];
    if (!selected) return;

    setError(null);
    onFileChange(null);
    setUploading(true);

    const formData = new FormData();
    formData.append("file", selected);

    try {
      const res = await fetch(
        `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/files/upload`,
        { method: "POST", body: formData },
      );
      const data = (await res.json()) as { detail?: string } & Partial<FileMetadata>;
      if (!res.ok) {
        setError(data.detail ?? "Upload failed.");
      } else {
        onFileChange(data as FileMetadata);
      }
    } catch {
      setError("Could not reach the server.");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function handleRemove() {
    onFileChange(null);
    setError(null);
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={uploading}
          className="text-xs rounded-md border border-neutral-200 dark:border-neutral-700 px-3 py-1.5 text-neutral-600 dark:text-neutral-400 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors disabled:opacity-40"
        >
          {uploading ? "Uploading…" : "Attach file"}
        </button>
        <span className="text-xs text-neutral-400 dark:text-neutral-500">
          .txt .md .py .js .ts .json .csv · max 1 MB
        </span>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          onChange={handleChange}
          className="hidden"
        />
      </div>

      {error && (
        <p className="text-xs text-red-500 dark:text-red-400">{error}</p>
      )}

      {uploadedFile && (
        <div className="rounded-lg border border-neutral-200 dark:border-neutral-800 p-3 space-y-2">
          <div className="flex items-start justify-between gap-2">
            <div className="space-y-0.5">
              <p className="text-xs font-medium text-neutral-800 dark:text-neutral-200">
                {uploadedFile.filename}
              </p>
              <p className="text-xs text-neutral-400 dark:text-neutral-500">
                {formatBytes(uploadedFile.size_bytes)} &middot;{" "}
                {uploadedFile.line_count} lines &middot;{" "}
                {uploadedFile.char_count} chars
                {uploadedFile.chunk_count > 0 && (
                  <> &middot; {uploadedFile.chunk_count} chunks</>
                )}
              </p>
            </div>
            <button
              type="button"
              onClick={handleRemove}
              className="text-xs text-neutral-400 dark:text-neutral-500 hover:text-neutral-600 dark:hover:text-neutral-300 transition-colors shrink-0"
            >
              Remove
            </button>
          </div>
          <pre className="text-xs text-neutral-600 dark:text-neutral-400 bg-neutral-50 dark:bg-neutral-900 rounded p-2 overflow-x-auto max-h-32 whitespace-pre-wrap break-all">
            {uploadedFile.preview}
          </pre>
        </div>
      )}
    </div>
  );
}
