export interface GitHubRepo {
  owner: string;
  name: string;
  full_name: string;
  default_branch: string;
  private: boolean;
  html_url: string;
}

export interface GitHubTreeItem {
  name: string;
  path: string;
  type: "file" | "dir";
  size: number;
  supported: boolean;
}

export interface ImportedFileItem {
  file_id: string | null;
  filename: string;
  path: string;
  chunk_count: number;
}

export interface SkippedFileItem {
  path: string;
  reason: "unsupported_type" | "too_large" | "ignored_folder" | "binary";
}

export interface ImportSummary {
  imported_count: number;
  skipped_count: number;
  files: ImportedFileItem[];
  skipped: SkippedFileItem[];
}
