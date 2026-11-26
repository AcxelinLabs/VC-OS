import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { buildRequest, validate, WorkflowForm } from "./workflow-form";
import { describeOutcome, TraceTable } from "./trace-table";
import type { TraceStep } from "@/types";

const ID = "5f0c2b8e-3d1a-4a7e-9b55-2f1e6c0d9a11";

describe("workflow request", () => {
  it("sends only the fields the chosen workflow accepts (the service forbids extras)", () => {
    const values = { startup_name: "Helios", sector: "Energy", stage: "Series A", template_type: "full_memo" };
    expect(buildRequest("portfolio_health", ID, values)).toEqual({ workflow_type: "portfolio_health", startup_id: ID, config: {} });
    expect(buildRequest("startup_intake", ID, values).config).toEqual({ startup_name: "Helios", template_type: "full_memo" });
    expect(buildRequest("market_scan", ` ${ID} `, values)).toEqual({
      workflow_type: "market_scan", startup_id: ID, config: { startup_name: "Helios", sector: "Energy", stage: "Series A" } });
  });

  it("validates the startup id and required fields", () => {
    expect(validate(buildRequest("portfolio_health", "not-a-uuid", {}))).toEqual({ startup_id: expect.any(String) });
    expect(Object.keys(validate(buildRequest("market_scan", ID, {})))).toEqual(["startup_name", "sector", "stage"]);
    expect(validate(buildRequest("portfolio_health", ID, {}))).toEqual({});
  });

  it("shows errors and does not submit an invalid form", async () => {
    const onSubmit = vi.fn();
    render(<WorkflowForm busy={false} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Run workflow" }));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Enter the startup's ID (a UUID).")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Startup ID"), ID);
    await userEvent.click(screen.getByRole("button", { name: "Run workflow" }));
    expect(onSubmit).toHaveBeenCalledWith({ workflow_type: "portfolio_health", startup_id: ID, config: {} });
  });
});

const step = (over: Partial<TraceStep>): TraceStep => ({
  id: crypto.randomUUID(), workflow_id: "w", agent_name: "financial_agent", step_index: 0, action: "tool_call",
  input_summary: "GET financial:/v1/financial/{startup_id}/kpis", output_summary: "status=200", tokens_used: 0,
  duration_ms: 12, timestamp: "2026-11-19T00:00:00Z", ...over,
});

describe("trace", () => {
  it("explains each recorded outcome (agent_guard.py formats)", () => {
    expect(describeOutcome(step({}))).toEqual({ text: "OK (HTTP 200)", tone: "ok" });
    expect(describeOutcome(step({ action: "blocked", output_summary: "blocked:not_on_allow_list" })))
      .toEqual({ text: "Blocked by the agent guard: this workflow is not allowed to call it", tone: "blocked" });
    expect(describeOutcome(step({ action: "error", output_summary: "HTTPStatusError status=404" })).text)
      .toBe("Failed: not found in this workspace (HTTP 404)");
    expect(describeOutcome(step({ action: "error", output_summary: "ConnectError" })).text)
      .toBe("Failed: the service could not be reached (ConnectError)");
  });

  it("orders steps and highlights blocked ones", () => {
    render(<TraceTable steps={[
      step({ step_index: 1, action: "blocked", output_summary: "blocked:privileged_action", agent_name: "memo_agent" }),
      step({ step_index: 0 }),
    ]} />);
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("financial agent");
    expect(rows[1]).toHaveTextContent("privileged action");
    expect(rows[1].className).toContain("bg-red-50");
  });
});
