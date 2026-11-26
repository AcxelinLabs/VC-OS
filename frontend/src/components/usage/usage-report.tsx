"use client";

import { useState } from "react";
import type { UsageLine, UsageWeek, WeeklyUsageReport } from "@/types";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { StatCard } from "@/components/ui/stat-card";
import { formatTokens, formatUsd, headline, modelName, weekLabel } from "./usage-format";
import { WeeklyCostChart } from "./weekly-cost-chart";

function LinesTable({ title, lines, nameOf }: { title: string; lines: UsageLine[]; nameOf: (k: string) => string }) {
  return (
    <Card>
      <CardHeader><h3 className="text-sm font-semibold text-gray-900">{title}</h3></CardHeader>
      <CardContent className="p-0">
        {lines.length === 0 ? (
          <p className="px-6 py-6 text-center text-sm text-gray-500">No usage this week.</p>
        ) : (
          <table className="w-full text-sm" aria-label={title}>
            <thead>
              <tr className="border-b border-gray-100 text-left text-xs text-gray-500">
                <th className="px-6 py-2 font-medium">Name</th>
                <th className="px-3 py-2 text-right font-medium">Calls</th>
                <th className="px-3 py-2 text-right font-medium">Input tokens</th>
                <th className="px-3 py-2 text-right font-medium">Output tokens</th>
                <th className="px-3 py-2 text-right font-medium">Cached reads</th>
                <th className="px-6 py-2 text-right font-medium">Cost</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((l) => (
                <tr key={l.key} className="border-b border-gray-50">
                  <td className="px-6 py-2 text-gray-900">{nameOf(l.key)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{l.calls}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatTokens(l.input_tokens)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatTokens(l.output_tokens)}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{formatTokens(l.cache_read_tokens)}</td>
                  <td className="px-6 py-2 text-right font-medium tabular-nums">{formatUsd(l.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  );
}

function WeeksTable({ weeks, selected, onSelect }: { weeks: UsageWeek[]; selected: string; onSelect: (w: string) => void }) {
  return (
    <table className="w-full text-sm" aria-label="Cost per week">
      <thead>
        <tr className="border-b border-gray-100 text-left text-xs text-gray-500">
          <th className="px-6 py-2 font-medium">Week (Monday, UTC)</th>
          <th className="px-3 py-2 text-right font-medium">Models</th>
          <th className="px-3 py-2 text-right font-medium">Web search</th>
          <th className="px-3 py-2 text-right font-medium">Model calls</th>
          <th className="px-6 py-2 text-right font-medium">Total</th>
        </tr>
      </thead>
      <tbody>
        {[...weeks].reverse().map((w) => (
          <tr key={w.week} aria-selected={w.week === selected} onClick={() => onSelect(w.week)}
              className={`cursor-pointer border-b border-gray-50 ${w.week === selected ? "bg-brand-50" : "hover:bg-gray-50"}`}>
            <td className="px-6 py-2 text-gray-900">
              {weekLabel(w)}
              {w.in_progress && <span className="ml-2 text-xs text-gray-500">in progress</span>}
            </td>
            <td className="px-3 py-2 text-right tabular-nums">{formatUsd(w.commercial_llm_cost_usd)}</td>
            <td className="px-3 py-2 text-right tabular-nums">{formatUsd(w.tool_cost_usd)}</td>
            <td className="px-3 py-2 text-right tabular-nums">{w.llm_calls}</td>
            <td className="px-6 py-2 text-right font-medium tabular-nums">{formatUsd(w.total_cost_usd)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** A tenant admin's weekly AI cost report (F19-NR-20). */
export function UsageReport({ report }: { report: WeeklyUsageReport }) {
  const { current, lastComplete } = headline(report.weeks);
  const fallback = (lastComplete ?? current)?.week ?? "";
  const [chosen, setChosen] = useState<string>(fallback);
  const selected = report.weeks.some((w) => w.week === chosen) ? chosen : fallback;
  const week = report.weeks.find((w) => w.week === selected);
  const anyUsage = report.weeks.some((w) => w.llm_calls + w.tool_calls > 0);
  const periodTotal = report.weeks.reduce((s, w) => s + w.total_cost_usd, 0);
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard title="This week so far" value={formatUsd(current?.total_cost_usd ?? 0)}
                  subtitle={current ? `${current.week} · in progress` : "—"} />
        <StatCard title="Last full week" value={formatUsd(lastComplete?.total_cost_usd ?? 0)}
                  subtitle={lastComplete ? weekLabel(lastComplete) : "—"} />
        <StatCard title={`Last ${report.weeks.length} weeks`} value={formatUsd(periodTotal)}
                  subtitle="Models + web search" />
      </div>
      <Card>
        <CardHeader><h2 className="text-base font-semibold text-gray-900">Total AI cost per week</h2></CardHeader>
        <CardContent>
          {anyUsage ? (
            <WeeklyCostChart weeks={report.weeks} selected={selected} onSelect={setChosen} />
          ) : (
            <p className="py-8 text-center text-sm text-gray-500">No AI usage recorded in this period.</p>
          )}
        </CardContent>
        <CardContent className="p-0">
          <WeeksTable weeks={report.weeks} selected={selected} onSelect={setChosen} />
        </CardContent>
      </Card>
      {week && (
        <div className="space-y-4">
          <h2 className="text-base font-semibold text-gray-900">
            {weekLabel(week)}{week.in_progress ? " (in progress)" : ""}
          </h2>
          {week.escalations > 0 && (
            <p className="text-sm text-gray-600">
              {week.escalations} call(s) were retried on a larger model after an invalid answer.
            </p>
          )}
          <LinesTable title="By model and tool" lines={week.by_model} nameOf={modelName} />
          <LinesTable title="By feature" lines={week.by_purpose} nameOf={(k) => k} />
        </div>
      )}
      <p className="text-xs text-gray-500">
        Costs are computed per call from the list prices in the model catalog (version {report.price_catalog_version}),
        in {report.currency}. Self-hosted models show their tokens at no cost. Weeks run Monday to Sunday (UTC).
        Only figures are stored — never prompts, answers or document text.
      </p>
    </div>
  );
}
