import type { CodeLabel } from "@/lib/guardrails";
import { cn } from "@/lib/utils";

const TONE: Record<CodeLabel["tone"], string> = {
  danger: "border-red-200 bg-red-50 text-red-800",
  warning: "border-amber-200 bg-amber-50 text-amber-800",
  info: "border-gray-200 bg-gray-50 text-gray-700",
};

/** Reason codes as labelled chips; the raw code stays available as a tooltip for reviewers. */
export function CodeBadges({ codes, className }: { codes: CodeLabel[]; className?: string }) {
  return (
    <ul className={cn("flex flex-wrap gap-2", className)} aria-label="Reasons">
      {codes.map((c) => (
        <li key={c.code} title={c.code} className={cn("rounded-md border px-2 py-0.5 text-xs", TONE[c.tone])}>
          {c.label}
          {c.count !== undefined && c.count > 1 ? ` ×${c.count}` : ""}
        </li>
      ))}
    </ul>
  );
}
