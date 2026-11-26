import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { UsageWeek, WeeklyUsageReport } from "@/types";
import { formatTokens, formatUsd, headline, modelName, weekLabel } from "./usage-format";
import { UsageReport } from "./usage-report";
import { WeeklyCostChart } from "./weekly-cost-chart";

const line = (key: string, cost: number, over = {}) => ({
  key, calls: 1, input_tokens: 1000, output_tokens: 100, cache_write_tokens: 0, cache_read_tokens: 0, cost_usd: cost, ...over,
});

const week = (n: number, over: Partial<UsageWeek> = {}): UsageWeek => ({
  week: `2026-W${n}`, week_start: `2026-11-${String(16 + (n - 47) * 7).padStart(2, "0")}T00:00:00Z`, in_progress: false,
  commercial_llm_cost_usd: 0, tool_cost_usd: 0, total_cost_usd: 0, llm_calls: 0, tool_calls: 0, escalations: 0,
  by_model: [], by_purpose: [], ...over,
});

const REPORT: WeeklyUsageReport = {
  tenant_id: "fund-a", currency: "USD", price_catalog_version: "2026-11-19.1",
  weeks: [
    week(45),
    week(46, { commercial_llm_cost_usd: 1.25, tool_cost_usd: 0.04, total_cost_usd: 1.29, llm_calls: 30, tool_calls: 5,
               escalations: 2,
               by_model: [line("anthropic:claude-sonnet-5-5", 1.2, { cache_read_tokens: 52000 }), line("tavily:search", 0.04, { calls: 5 }),
                          line("ollama:llama3.2", 0)],
               by_purpose: [line("memo.section", 1.2), line("risk.adverse_events", 0.04)] }),
    week(47, { in_progress: true, commercial_llm_cost_usd: 0.0015, total_cost_usd: 0.0015, llm_calls: 1,
               by_model: [line("anthropic:claude-haiku-5-5", 0.0015)], by_purpose: [line("screening.score", 0.0015)] }),
  ],
};

describe("usage formatting", () => {
  it("keeps small AI costs visible and labels weeks by their Monday", () => {
    expect(formatUsd(0)).toBe("$0.00");
    expect(formatUsd(0.0015)).toBe("$0.0015");
    expect(formatUsd(1.29)).toBe("$1.29");
    expect(formatUsd(12345.6)).toBe("$12,346");
    expect(formatTokens(52000)).toBe("52K");
    expect(formatTokens(1500)).toBe("1.5K");
    expect(weekLabel({ week: "2026-W47", week_start: "2026-11-16T00:00:00Z" })).toBe("2026-W47 · 16 Nov");
  });

  it("names catalog models and tools", () => {
    expect(modelName("anthropic:claude-sonnet-5-5")).toBe("Claude sonnet 5.5");
    expect(modelName("ollama:llama3.2")).toBe("llama3.2 (self-hosted)");
    expect(modelName("tavily:search")).toBe("Web search (Tavily)");
  });

  it("finds the current and the last complete week", () => {
    const { current, lastComplete } = headline(REPORT.weeks);
    expect(current?.week).toBe("2026-W47");
    expect(lastComplete?.week).toBe("2026-W46");
  });
});

describe("UsageReport", () => {
  it("shows headline figures, the weekly table and the last full week's breakdown", () => {
    render(<UsageReport report={REPORT} />);
    expect(screen.getByText("This week so far").parentElement).toHaveTextContent("$0.0015");
    expect(screen.getByText("Last full week").parentElement).toHaveTextContent("$1.29");
    expect(screen.getByText("Last 3 weeks").parentElement).toHaveTextContent("$1.29");      // 1.2915 rounded

    const weeks = screen.getByRole("table", { name: "Cost per week" });
    const rows = within(weeks).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.firstElementChild?.textContent)).toEqual([
      `${weekLabel(REPORT.weeks[2])}in progress`, weekLabel(REPORT.weeks[1]), weekLabel(REPORT.weeks[0])]);  // newest first

    const models = screen.getByRole("table", { name: "By model and tool" });
    expect(within(models).getByText("Claude sonnet 5.5")).toBeInTheDocument();
    expect(within(models).getByText("52K")).toBeInTheDocument();
    expect(within(models).getByText("llama3.2 (self-hosted)").closest("tr")).toHaveTextContent("$0.00");
    expect(screen.getByText(/2 call\(s\) were retried on a larger model/)).toBeInTheDocument();
    expect(screen.getByText(/catalog \(version 2026-11-19.1\)/)).toBeInTheDocument();
  });

  it("switches the breakdown when another week is chosen", async () => {
    render(<UsageReport report={REPORT} />);
    await userEvent.click(screen.getByRole("button", { name: /2026-W47.*week in progress/ }));
    const models = screen.getByRole("table", { name: "By model and tool" });
    expect(within(models).getByText("Claude haiku 5.5")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /2026-W47.*\(in progress\)/ })).toBeInTheDocument();
  });

  it("says so when there was no usage at all", () => {
    render(<UsageReport report={{ ...REPORT, weeks: [week(46), week(47, { in_progress: true })] }} />);
    expect(screen.getByText("No AI usage recorded in this period.")).toBeInTheDocument();
    expect(screen.getAllByText("No usage this week.")).toHaveLength(2);
  });
});

describe("WeeklyCostChart", () => {
  it("scales bars to the highest week and shows the split on hover", async () => {
    render(<WeeklyCostChart weeks={REPORT.weeks} />);
    const bars = screen.getAllByTestId("cost-bar");
    expect(bars.map((b) => b.style.height)).toEqual(["2px", "160px", "2px"]);   // empty / max / tiny week stays visible
    await userEvent.hover(screen.getByRole("button", { name: /2026-W46/ }));
    expect(screen.getByRole("tooltip")).toHaveTextContent("Models $1.25 · Web search $0.04");
  });
});
