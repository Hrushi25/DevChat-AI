"use client";

import { useState } from "react";
import type { ReactElement, ReactNode } from "react";

// ── Types ──────────────────────────────────────────────────────────────────────

interface CodeSeg { type: "code"; lang: string; code: string }
interface TextSeg { type: "text"; content: string }
type Segment = CodeSeg | TextSeg;

// ── Code block with copy button ────────────────────────────────────────────────

function CodeBlock({ lang, code }: { lang: string; code: string }): ReactElement {
  const [copied, setCopied] = useState(false);

  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // clipboard unavailable — silently ignore
    }
  }

  return (
    <div className="my-3 rounded-lg overflow-hidden border border-neutral-200 dark:border-neutral-700">
      <div className="flex items-center justify-between px-3 py-1.5 bg-neutral-100 dark:bg-neutral-800 border-b border-neutral-200 dark:border-neutral-700">
        <span className="text-xs font-mono text-neutral-500 dark:text-neutral-400">
          {lang || "code"}
        </span>
        <button
          type="button"
          onClick={copy}
          className="text-xs text-neutral-400 dark:text-neutral-500 hover:text-neutral-700 dark:hover:text-neutral-300 transition-colors"
        >
          {copied ? "Copied!" : "Copy"}
        </button>
      </div>
      <pre className="overflow-x-auto p-3 bg-neutral-50 dark:bg-neutral-900">
        <code className="text-xs font-mono text-neutral-800 dark:text-neutral-200 leading-relaxed">
          {code}
        </code>
      </pre>
    </div>
  );
}

// ── Inline markdown: **bold**, *italic*, `code` ────────────────────────────────

function renderInline(text: string, baseKey: string): ReactNode[] {
  const re = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
  const result: ReactNode[] = [];
  let last = 0;
  let idx = 0;
  let m: RegExpExecArray | null;

  while ((m = re.exec(text)) !== null) {
    if (m.index > last) result.push(text.slice(last, m.index));
    const raw = m[0];
    const k = `${baseKey}-i${idx++}`;
    if (raw[0] === "`") {
      result.push(
        <code key={k} className="px-1 py-0.5 rounded text-xs bg-neutral-100 dark:bg-neutral-800 font-mono text-neutral-800 dark:text-neutral-200">
          {raw.slice(1, -1)}
        </code>,
      );
    } else if (raw.startsWith("**")) {
      result.push(<strong key={k} className="font-semibold">{raw.slice(2, -2)}</strong>);
    } else {
      result.push(<em key={k} className="italic">{raw.slice(1, -1)}</em>);
    }
    last = re.lastIndex;
  }
  if (last < text.length) result.push(text.slice(last));
  return result;
}

// ── Block-level text renderer ──────────────────────────────────────────────────

function TextSegment({ content, segKey }: { content: string; segKey: string }): ReactElement {
  const lines = content.split("\n");
  const elements: ReactNode[] = [];
  let paraLines: string[] = [];
  let i = 0;

  function flushPara(): void {
    if (paraLines.length === 0) return;
    const joined = paraLines.join(" ");
    elements.push(
      <p key={`${segKey}-p${i}`} className="text-sm leading-relaxed mb-2 last:mb-0">
        {renderInline(joined, `${segKey}-p${i}`)}
      </p>,
    );
    paraLines = [];
  }

  while (i < lines.length) {
    const raw = lines[i];
    const t = raw.trimEnd();

    if (!t.trim()) { flushPara(); i++; continue; }

    if (/^# /.test(t)) {
      flushPara();
      elements.push(<h3 key={`${segKey}-h${i}`} className="text-sm font-bold mt-3 mb-1">{renderInline(t.slice(2), `${segKey}-h${i}`)}</h3>);
      i++; continue;
    }
    if (/^## /.test(t)) {
      flushPara();
      elements.push(<h4 key={`${segKey}-h${i}`} className="text-sm font-semibold mt-2 mb-1">{renderInline(t.slice(3), `${segKey}-h${i}`)}</h4>);
      i++; continue;
    }
    if (/^### /.test(t)) {
      flushPara();
      elements.push(<h5 key={`${segKey}-h${i}`} className="text-xs font-semibold mt-2 mb-1">{renderInline(t.slice(4), `${segKey}-h${i}`)}</h5>);
      i++; continue;
    }
    if (/^-{3,}$/.test(t.trim())) {
      flushPara();
      elements.push(<hr key={`${segKey}-hr${i}`} className="my-2 border-neutral-200 dark:border-neutral-700" />);
      i++; continue;
    }

    // List items — collect consecutive lines of same list type
    const isUl = /^[-*] /.test(t);
    const isOl = /^\d+\. /.test(t);
    if (isUl || isOl) {
      flushPara();
      const items: string[] = [];
      while (i < lines.length) {
        const l = lines[i].trimEnd();
        if (!l.trim()) break;
        if (isOl && /^\d+\. /.test(l)) { items.push(l.replace(/^\d+\. /, "")); i++; }
        else if (isUl && /^[-*] /.test(l)) { items.push(l.slice(2)); i++; }
        else break;
      }
      const Tag = isOl ? "ol" : "ul";
      elements.push(
        <Tag key={`${segKey}-list${i}`} className={`mb-2 pl-4 space-y-0.5 text-sm ${isOl ? "list-decimal" : "list-disc"}`}>
          {items.map((item, li) => (
            <li key={li}>{renderInline(item, `${segKey}-li${i}-${li}`)}</li>
          ))}
        </Tag>,
      );
      continue;
    }

    paraLines.push(t);
    i++;
  }

  flushPara();
  return <>{elements}</>;
}

// ── Segment parser ─────────────────────────────────────────────────────────────

function parseSegments(content: string): Segment[] {
  const segments: Segment[] = [];
  const closedFence = /```(\w*)\n?([\s\S]*?)```/g;
  let last = 0;
  let m: RegExpExecArray | null;

  while ((m = closedFence.exec(content)) !== null) {
    if (m.index > last) segments.push({ type: "text", content: content.slice(last, m.index) });
    segments.push({ type: "code", lang: m[1] ?? "", code: (m[2] ?? "").replace(/\n$/, "") });
    last = closedFence.lastIndex;
  }

  const remaining = content.slice(last);
  if (remaining) {
    // Check for unclosed fence (mid-stream during SSE)
    const openAt = remaining.search(/(?:^|\n)```\w*/);
    if (openAt >= 0) {
      const splitAt = remaining[openAt] === "\n" ? openAt + 1 : openAt;
      if (splitAt > 0) segments.push({ type: "text", content: remaining.slice(0, splitAt) });
      const fenceText = remaining.slice(splitAt);
      const langMatch = fenceText.match(/^```(\w*)/);
      const newlineAt = fenceText.indexOf("\n");
      segments.push({
        type: "code",
        lang: langMatch?.[1] ?? "",
        code: newlineAt >= 0 ? fenceText.slice(newlineAt + 1) : "",
      });
    } else {
      segments.push({ type: "text", content: remaining });
    }
  }

  return segments;
}

// ── Main export ────────────────────────────────────────────────────────────────

export default function MarkdownRenderer({ content }: { content: string }): ReactElement {
  const segments = parseSegments(content);
  return (
    <div className="text-sm">
      {segments.map((seg, i) =>
        seg.type === "code" ? (
          <CodeBlock key={i} lang={seg.lang} code={seg.code} />
        ) : (
          <TextSegment key={i} content={seg.content} segKey={`s${i}`} />
        ),
      )}
    </div>
  );
}
