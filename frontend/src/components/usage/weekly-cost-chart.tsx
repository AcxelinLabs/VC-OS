"use client";

import { useState } from "react";
import type { UsageWeek } from "@/types";
import { formatUsd, weekLabel } from "./usage-format";

const PLOT_HEIGHT = 160;

/**
 * Total AI cost per ISO week. One series, so no legend box: the card title names it. Bars are
 * anchored to the baseline with rounded data-ends; the in-progress week is drawn lighter and says
 * so in its label. Hover or keyboard focus shows the split (models vs web search). The weeks table
 * next to the chart is its table view.
 */
export function WeeklyCostChart({ weeks, selected, onSelect }: {
  weeks: UsageWeek[]; selected?: string; onSelect?: (week: string) => void;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const max = Math.max(0, ...weeks.map((w) => w.total_cost_usd));
  const shown = weeks.find((w) => w.week === (hover ?? selected)) ?? null;
  return (
    <figure aria-label="Total AI cost per week">
      <div className="relative">
        <div className="flex items-end gap-1 border-b border-gray-200" style={{ height: PLOT_HEIGHT }}>
          {weeks.map((w) => {
            const h = max > 0 ? Math.max(2, Math.round((w.total_cost_usd / max) * PLOT_HEIGHT)) : 2;
            const active = w.week === selected;
            return (
              <button
                key={w.week}
                type="button"
                aria-label={`${weekLabel(w)}: ${formatUsd(w.total_cost_usd)}${w.in_progress ? " (week in progress)" : ""}`}
                aria-pressed={active}
                onClick={() => onSelect?.(w.week)}
                onMouseEnter={() => setHover(w.week)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(w.week)}
                onBlur={() => setHover(null)}
                className="group flex h-full flex-1 items-end justify-center px-0.5 focus:outline-none"
              >
                <span
                  data-testid="cost-bar"
                  style={{ height: h }}
                  className={[
                    "block w-full max-w-[28px] rounded-t",
                    w.in_progress ? "bg-brand-200" : "bg-brand-600",
                    active ? "ring-2 ring-brand-300 ring-offset-2" : "",
                    "group-hover:opacity-80 group-focus-visible:ring-2 group-focus-visible:ring-brand-400",
                  ].join(" ")}
                />
              </button>
            );
          })}
        </div>
        {shown && (
          <div role="tooltip" className="pointer-events-none absolute right-0 top-0 rounded-md border border-gray-200 bg-white px-3 py-2 text-xs shadow-sm">
            <p className="font-medium text-gray-900">{weekLabel(shown)}{shown.in_progress ? " — in progress" : ""}</p>
            <p className="text-gray-700">Total {formatUsd(shown.total_cost_usd)}</p>
            <p className="text-gray-500">
              Models {formatUsd(shown.commercial_llm_cost_usd)} · Web search {formatUsd(shown.tool_cost_usd)}
            </p>
          </div>
        )}
      </div>
      <figcaption className="mt-1 flex justify-between text-xs text-gray-500">
        <span>{weeks[0]?.week}</span>
        <span>Highest week {formatUsd(max)}</span>
        <span>{weeks[weeks.length - 1]?.week}</span>
      </figcaption>
    </figure>
  );
}
