import type { UsageWeek } from "@/types";

/** USD for AI spend: small amounts keep enough decimals to be meaningful ($0.0015, not $0). */
export function formatUsd(value: number): string {
  if (value === 0) return "$0.00";
  if (Math.abs(value) < 0.01) return `$${value.toFixed(4)}`;
  if (Math.abs(value) < 1000) return `$${value.toFixed(2)}`;
  return `$${value.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export function formatTokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 10_000) return `${(n / 1_000).toFixed(0)}K`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n);
}

/** "2026-W47 · 16 Nov" (the week's Monday, UTC). */
export function weekLabel(w: Pick<UsageWeek, "week" | "week_start">): string {
  const d = new Date(w.week_start);
  return `${w.week} · ${d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })}`;
}

/** Readable names for catalog keys ("provider:model"). */
export function modelName(key: string): string {
  const i = key.indexOf(":");
  const provider = i >= 0 ? key.slice(0, i) : "";
  const model = i >= 0 ? key.slice(i + 1) : key;
  if (provider === "tavily") return "Web search (Tavily)";
  if (provider === "ollama") return `${model} (self-hosted)`;
  return model.replace(/^claude-/, "Claude ").replace(/-(\d+)-(\d+)$/, " $1.$2");
}

/** The current (in-progress) week and the latest complete week. */
export function headline(weeks: UsageWeek[]) {
  const current = weeks.find((w) => w.in_progress) ?? null;
  const complete = weeks.filter((w) => !w.in_progress);
  return { current, lastComplete: complete.length ? complete[complete.length - 1] : null };
}
