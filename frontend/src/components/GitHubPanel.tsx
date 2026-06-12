"use client";

import { useState } from "react";
import type { GitHubRepo, GitHubTreeItem, ImportSummary } from "@/types/github";
import type { FileMetadata } from "@/components/FileUpload";

interface GitHubPanelProps {
  onFileImported: (file: FileMetadata | null) => void;
  chatId?: string | null;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const SKIP_REASON_LABEL: Record<string, string> = {
  unsupported_type: "unsupported type",
  too_large: "too large",
  ignored_folder: "ignored folder",
  binary: "binary file",
};

export default function GitHubPanel({ onFileImported, chatId }: GitHubPanelProps) {
  const [expanded, setExpanded] = useState(false);
  const [token, setToken] = useState("");
  const [repos, setRepos] = useState<GitHubRepo[]>([]);
  const [selectedRepo, setSelectedRepo] = useState<GitHubRepo | null>(null);
  const [branch, setBranch] = useState("");
  const [currentPath, setCurrentPath] = useState("");
  const [pathHistory, setPathHistory] = useState<string[]>([]);
  const [treeItems, setTreeItems] = useState<GitHubTreeItem[]>([]);

  const [isLoadingRepos, setIsLoadingRepos] = useState(false);
  const [isLoadingTree, setIsLoadingTree] = useState(false);
  const [importingPath, setImportingPath] = useState<string | null>(null);
  const [isImportingFolder, setIsImportingFolder] = useState(false);
  const [isIndexingRepo, setIsIndexingRepo] = useState(false);

  const [importSummary, setImportSummary] = useState<ImportSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  const api = process.env.NEXT_PUBLIC_API_BASE_URL;
  const activeBranch = branch || selectedRepo?.default_branch || "main";

  async function handleLoadRepos() {
    if (!token) return;
    setError(null);
    setIsLoadingRepos(true);
    try {
      const res = await fetch(`${api}/api/github/repos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, per_page: 50 }),
      });
      const data = (await res.json()) as { detail?: string; repositories?: GitHubRepo[] };
      if (!res.ok) { setError(data.detail ?? "Failed to load repositories."); return; }
      setRepos(data.repositories ?? []);
      setSelectedRepo(null);
      setBranch("");
      setTreeItems([]);
      setCurrentPath("");
      setPathHistory([]);
      setImportSummary(null);
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsLoadingRepos(false);
    }
  }

  async function loadTree(repo: GitHubRepo, path: string, branchOverride?: string) {
    setError(null);
    setImportSummary(null);
    setIsLoadingTree(true);
    const useBranch = branchOverride ?? activeBranch;
    try {
      const res = await fetch(`${api}/api/github/tree`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, owner: repo.owner, repo: repo.name, branch: useBranch, path }),
      });
      const data = (await res.json()) as { detail?: string; items?: GitHubTreeItem[] };
      if (!res.ok) { setError(data.detail ?? "Failed to load repository tree."); return; }
      setTreeItems(data.items ?? []);
      setCurrentPath(path);
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsLoadingTree(false);
    }
  }

  function handleSelectRepo(repo: GitHubRepo) {
    setSelectedRepo(repo);
    setBranch("");
    setTreeItems([]);
    setCurrentPath("");
    setPathHistory([]);
    setImportSummary(null);
    loadTree(repo, "", repo.default_branch);
  }

  function handleEnterFolder(item: GitHubTreeItem) {
    if (!selectedRepo) return;
    setPathHistory((h) => [...h, currentPath]);
    loadTree(selectedRepo, item.path);
  }

  function handleBack() {
    if (!selectedRepo || pathHistory.length === 0) return;
    const prev = pathHistory[pathHistory.length - 1];
    setPathHistory((h) => h.slice(0, -1));
    loadTree(selectedRepo, prev);
  }

  async function handleImportFile(item: GitHubTreeItem) {
    if (!selectedRepo || !token) return;
    setError(null);
    setImportingPath(item.path);
    try {
      const res = await fetch(`${api}/api/github/import-file`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          owner: selectedRepo.owner,
          repo: selectedRepo.name,
          branch: activeBranch,
          path: item.path,
          chat_id: chatId ?? null,
        }),
      });
      const data = (await res.json()) as {
        detail?: string;
        file_id?: string | null;
        filename?: string;
        content_type?: string;
        size_bytes?: number;
        line_count?: number;
        char_count?: number;
        chunk_count?: number;
        preview?: string;
        content?: string;
        owner?: string;
        repo?: string;
        branch?: string;
        path?: string;
      };
      if (!res.ok) { setError(data.detail ?? "Failed to import file."); return; }
      onFileImported({
        file_id: data.file_id ?? null,
        filename: data.filename ?? item.name,
        content_type: data.content_type ?? "text/plain",
        size_bytes: data.size_bytes ?? 0,
        line_count: data.line_count ?? 0,
        char_count: data.char_count ?? 0,
        chunk_count: data.chunk_count ?? 0,
        preview: data.preview ?? "",
        content: data.content ?? "",
        source: "github",
        source_owner: data.owner,
        source_repo: data.repo,
        source_branch: data.branch,
        source_path: data.path,
      });
    } catch {
      setError("Could not reach the server.");
    } finally {
      setImportingPath(null);
    }
  }

  async function handleImportFolder() {
    if (!selectedRepo || !token) return;
    setError(null);
    setImportSummary(null);
    setIsImportingFolder(true);
    try {
      const res = await fetch(`${api}/api/github/import-folder`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          owner: selectedRepo.owner,
          repo: selectedRepo.name,
          branch: activeBranch,
          path: currentPath,
          chat_id: chatId ?? null,
          max_files: 25,
        }),
      });
      const data = (await res.json()) as { detail?: string } & Partial<{
        imported_count: number; skipped_count: number;
        files: { file_id: string | null; filename: string; path: string; chunk_count: number }[];
        skipped: { path: string; reason: string }[];
      }>;
      if (!res.ok) { setError(data.detail ?? "Failed to import folder."); return; }
      setImportSummary({
        imported_count: data.imported_count ?? 0,
        skipped_count: data.skipped_count ?? 0,
        files: (data.files ?? []) as ImportSummary["files"],
        skipped: (data.skipped ?? []) as ImportSummary["skipped"],
      });
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsImportingFolder(false);
    }
  }

  async function handleIndexRepo() {
    if (!selectedRepo || !token) return;
    setError(null);
    setImportSummary(null);
    setIsIndexingRepo(true);
    try {
      const res = await fetch(`${api}/api/github/index-repo`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token,
          owner: selectedRepo.owner,
          repo: selectedRepo.name,
          branch: activeBranch,
          chat_id: chatId ?? null,
          max_files: 50,
        }),
      });
      const data = (await res.json()) as { detail?: string } & Partial<{
        imported_count: number; skipped_count: number;
        files: { file_id: string | null; filename: string; path: string; chunk_count: number }[];
        skipped: { path: string; reason: string }[];
      }>;
      if (!res.ok) { setError(data.detail ?? "Failed to index repository."); return; }
      setImportSummary({
        imported_count: data.imported_count ?? 0,
        skipped_count: data.skipped_count ?? 0,
        files: (data.files ?? []) as ImportSummary["files"],
        skipped: (data.skipped ?? []) as ImportSummary["skipped"],
      });
    } catch {
      setError("Could not reach the server.");
    } finally {
      setIsIndexingRepo(false);
    }
  }

  const isBusy = isImportingFolder || isIndexingRepo;
  const breadcrumb = selectedRepo
    ? `${selectedRepo.owner}/${selectedRepo.name}${currentPath ? `/${currentPath}` : ""}`
    : null;

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={() => setExpanded(!expanded)}
        className="text-xs rounded-md border border-neutral-200 dark:border-neutral-700 px-3 py-1.5 text-neutral-600 dark:text-neutral-400 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors"
      >
        {expanded ? "Hide GitHub panel" : "Connect GitHub repo"}
      </button>

      {expanded && (
        <div className="rounded-lg border border-neutral-200 dark:border-neutral-800 p-3 space-y-3">
          {/* Token input */}
          <div className="flex gap-2">
            <input
              type="password"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleLoadRepos()}
              placeholder="GitHub Personal Access Token"
              className="flex-1 rounded-md border border-neutral-200 dark:border-neutral-700 bg-transparent px-3 py-1.5 text-xs outline-none focus:ring-2 focus:ring-neutral-400 dark:focus:ring-neutral-500 placeholder:text-neutral-400 dark:placeholder:text-neutral-600"
            />
            <button
              type="button"
              onClick={handleLoadRepos}
              disabled={!token || isLoadingRepos}
              className="rounded-md border border-neutral-200 dark:border-neutral-700 px-3 py-1.5 text-xs text-neutral-600 dark:text-neutral-400 hover:bg-neutral-100 dark:hover:bg-neutral-800 transition-colors disabled:opacity-40 shrink-0"
            >
              {isLoadingRepos ? "Loading…" : "Load repos"}
            </button>
          </div>

          {/* Repo selector */}
          {repos.length > 0 && (
            <select
              value={selectedRepo?.full_name ?? ""}
              onChange={(e) => {
                const repo = repos.find((r) => r.full_name === e.target.value);
                if (repo) handleSelectRepo(repo);
              }}
              className="w-full rounded-md border border-neutral-200 dark:border-neutral-700 bg-white dark:bg-neutral-900 px-3 py-1.5 text-xs text-neutral-700 dark:text-neutral-300 outline-none focus:ring-2 focus:ring-neutral-400 dark:focus:ring-neutral-500"
            >
              <option value="">Select a repository…</option>
              {repos.map((r) => (
                <option key={r.full_name} value={r.full_name}>
                  {r.full_name}{r.private ? " (private)" : ""}
                </option>
              ))}
            </select>
          )}

          {/* Branch input + repo-level actions */}
          {selectedRepo && (
            <div className="flex gap-2 items-center">
              <input
                type="text"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && selectedRepo) loadTree(selectedRepo, "", branch || selectedRepo.default_branch);
                }}
                placeholder={selectedRepo.default_branch}
                className="w-28 rounded-md border border-neutral-200 dark:border-neutral-700 bg-transparent px-2 py-1 text-xs outline-none focus:ring-2 focus:ring-neutral-400 dark:focus:ring-neutral-500 placeholder:text-neutral-400 dark:placeholder:text-neutral-600"
              />
              <button
                type="button"
                onClick={() => selectedRepo && loadTree(selectedRepo, "", activeBranch)}
                disabled={isLoadingTree}
                className="text-xs text-neutral-500 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-300 transition-colors disabled:opacity-40"
              >
                Reload
              </button>
              <div className="flex-1" />
              <button
                type="button"
                onClick={handleIndexRepo}
                disabled={isBusy}
                className="text-xs rounded-md bg-violet-600 hover:bg-violet-700 text-white px-2.5 py-1 transition-colors disabled:opacity-40 shrink-0"
              >
                {isIndexingRepo ? "Indexing…" : "Index repo"}
              </button>
            </div>
          )}

          {/* File tree */}
          {selectedRepo && (
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-neutral-500 dark:text-neutral-400 font-mono truncate">
                  {breadcrumb}
                </p>
                <div className="flex items-center gap-2 shrink-0">
                  {pathHistory.length > 0 && (
                    <button
                      type="button"
                      onClick={handleBack}
                      className="text-xs text-neutral-500 dark:text-neutral-400 hover:text-neutral-700 dark:hover:text-neutral-300 transition-colors"
                    >
                      Back
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleImportFolder}
                    disabled={isBusy || isLoadingTree}
                    className="text-xs rounded-md border border-emerald-300 dark:border-emerald-700 text-emerald-600 dark:text-emerald-400 px-2 py-0.5 hover:bg-emerald-50 dark:hover:bg-emerald-950 transition-colors disabled:opacity-40"
                  >
                    {isImportingFolder ? "Importing…" : "Import folder"}
                  </button>
                </div>
              </div>

              {isLoadingTree ? (
                <p className="text-xs text-neutral-400 dark:text-neutral-500 py-2">Loading…</p>
              ) : treeItems.length === 0 ? (
                <p className="text-xs text-neutral-400 dark:text-neutral-500 py-2">Empty directory.</p>
              ) : (
                <div className="max-h-48 overflow-y-auto rounded-md border border-neutral-100 dark:border-neutral-800">
                  {treeItems.map((item) => (
                    <div
                      key={item.path}
                      className="flex items-center justify-between gap-2 px-2 py-1.5 border-b border-neutral-100 dark:border-neutral-800 last:border-0 hover:bg-neutral-50 dark:hover:bg-neutral-800/50"
                    >
                      <span
                        className={`text-xs font-mono truncate ${
                          item.type === "dir"
                            ? "font-medium text-neutral-700 dark:text-neutral-300"
                            : item.supported
                              ? "text-neutral-700 dark:text-neutral-300"
                              : "text-neutral-400 dark:text-neutral-600"
                        }`}
                      >
                        {item.type === "dir" ? `${item.name}/` : item.name}
                      </span>

                      <div className="flex items-center gap-2 shrink-0">
                        {item.type === "file" && item.size > 0 && (
                          <span className="text-xs text-neutral-400 dark:text-neutral-600">
                            {formatBytes(item.size)}
                          </span>
                        )}
                        {item.type === "dir" ? (
                          <button
                            type="button"
                            onClick={() => handleEnterFolder(item)}
                            className="text-xs text-neutral-500 dark:text-neutral-400 hover:text-neutral-800 dark:hover:text-neutral-200 transition-colors"
                          >
                            Open
                          </button>
                        ) : item.supported ? (
                          <button
                            type="button"
                            onClick={() => handleImportFile(item)}
                            disabled={importingPath === item.path || isBusy}
                            className="text-xs text-emerald-600 dark:text-emerald-400 hover:text-emerald-700 dark:hover:text-emerald-300 transition-colors disabled:opacity-40"
                          >
                            {importingPath === item.path ? "Importing…" : "Import"}
                          </button>
                        ) : (
                          <span className="text-xs text-neutral-400 dark:text-neutral-600">
                            unsupported
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Import / index summary */}
          {importSummary && (
            <div className="rounded-md border border-neutral-200 dark:border-neutral-800 p-2.5 space-y-1.5">
              <p className="text-xs font-medium text-emerald-600 dark:text-emerald-400">
                Imported {importSummary.imported_count} file{importSummary.imported_count !== 1 ? "s" : ""}
                {importSummary.skipped_count > 0 ? `, skipped ${importSummary.skipped_count}` : ""}
              </p>
              {importSummary.files.length > 0 && (
                <div className="space-y-0.5 max-h-24 overflow-y-auto">
                  {importSummary.files.map((f) => (
                    <p key={f.path} className="text-xs text-neutral-500 dark:text-neutral-400 font-mono truncate">
                      {f.path}
                      {f.chunk_count > 0 && (
                        <span className="ml-1 text-neutral-400 dark:text-neutral-600">
                          ({f.chunk_count} chunk{f.chunk_count !== 1 ? "s" : ""})
                        </span>
                      )}
                    </p>
                  ))}
                </div>
              )}
              {importSummary.skipped.length > 0 && (
                <details className="text-xs">
                  <summary className="cursor-pointer text-neutral-400 dark:text-neutral-500 select-none">
                    {importSummary.skipped_count} skipped
                  </summary>
                  <div className="mt-1 space-y-0.5 max-h-20 overflow-y-auto">
                    {importSummary.skipped.map((s) => (
                      <p key={s.path} className="text-neutral-400 dark:text-neutral-500 font-mono truncate">
                        {s.path}{" "}
                        <span className="not-italic">({SKIP_REASON_LABEL[s.reason] ?? s.reason})</span>
                      </p>
                    ))}
                  </div>
                </details>
              )}
              {!chatId && importSummary.imported_count > 0 && (
                <p className="text-xs text-amber-600 dark:text-amber-400">
                  Send a message first to create a chat session — imported files will be usable once a chat is active.
                </p>
              )}
            </div>
          )}

          {error && (
            <p className="text-xs text-red-500 dark:text-red-400">{error}</p>
          )}
        </div>
      )}
    </div>
  );
}
