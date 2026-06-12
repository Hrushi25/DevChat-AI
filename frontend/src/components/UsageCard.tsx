"use client";

import { useEffect, useState } from "react";

interface UsageSummary {
  user_id: string;
  today: {
    messages: number;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    estimated_cost: number;
  };
  limits: {
    daily_message_limit: number;
    daily_token_limit: number;
    daily_cost_limit: number;
  };
  rate_limiting_enabled: boolean;
}

function formatCost(cost: number): string {
  return `$${cost.toFixed(4)}`;
}

function formatTokens(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

export default function UsageCard() {
  const [summary, setSummary] = useState<UsageSummary | null>(null);

  useEffect(() => {
    async function fetchSummary() {
      try {
        const res = await fetch(
          `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/usage/summary`,
        );
        if (!res.ok) return;
        setSummary((await res.json()) as UsageSummary);
      } catch {
        // non-critical — silently ignore
      }
    }
    fetchSummary();
  }, []);

  if (!summary) return null;

  const { today, limits, rate_limiting_enabled } = summary;

  return (
    <div className="p-3 border-t border-neutral-200 dark:border-neutral-800 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-neutral-500 dark:text-neutral-400">
          Usage today
        </span>
        <span
          className={`text-xs px-1.5 py-0.5 rounded font-medium ${
            rate_limiting_enabled
              ? "bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-400"
              : "bg-neutral-100 dark:bg-neutral-800 text-neutral-500 dark:text-neutral-400"
          }`}
        >
          {rate_limiting_enabled ? "limited" : "unlimited"}
        </span>
      </div>

      <div className="space-y-1">
        <Row
          label="Messages"
          value={String(today.messages)}
          limit={rate_limiting_enabled ? `/ ${limits.daily_message_limit}` : undefined}
          warn={
            rate_limiting_enabled &&
            today.messages >= limits.daily_message_limit * 0.8
          }
        />
        <Row
          label="Tokens"
          value={formatTokens(today.total_tokens)}
          limit={
            rate_limiting_enabled
              ? `/ ${formatTokens(limits.daily_token_limit)}`
              : undefined
          }
          warn={
            rate_limiting_enabled &&
            today.total_tokens >= limits.daily_token_limit * 0.8
          }
        />
        <Row
          label="Cost"
          value={formatCost(today.estimated_cost)}
          limit={
            rate_limiting_enabled
              ? `/ ${formatCost(limits.daily_cost_limit)}`
              : undefined
          }
          warn={
            rate_limiting_enabled &&
            today.estimated_cost >= limits.daily_cost_limit * 0.8
          }
        />
      </div>
    </div>
  );
}

function Row({
  label,
  value,
  limit,
  warn,
}: {
  label: string;
  value: string;
  limit?: string;
  warn?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-1">
      <span className="text-xs text-neutral-500 dark:text-neutral-400">{label}</span>
      <span
        className={`text-xs font-mono tabular-nums ${
          warn
            ? "text-amber-600 dark:text-amber-400 font-semibold"
            : "text-neutral-700 dark:text-neutral-300"
        }`}
      >
        {value}
        {limit && (
          <span className="text-neutral-400 dark:text-neutral-500 font-normal">
            {" "}
            {limit}
          </span>
        )}
      </span>
    </div>
  );
}
