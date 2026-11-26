import type { TraceStep } from "@/types";
import { Badge } from "@/components/ui/badge";

const BLOCK_REASONS: Record<string, string> = {
  unknown_endpoint: "the endpoint is not registered",
  privileged_action: "it is a privileged action (approve, publish, send, delete, export)",
  not_on_allow_list: "this workflow is not allowed to call it",
  no_caller_token: "the request carried no user token",
  invalid_path_parameter: "a path parameter was not a valid ID",
  missing_path_parameter: "a required path parameter was missing",
};

/** Plain-language outcome of one traced agent step. */
export function describeOutcome(step: TraceStep): { text: string; tone: "ok" | "blocked" | "failed" } {
  const outcome = step.output_summary || "";
  if (step.action === "blocked") {
    const code = outcome.replace(/^blocked:/, "");
    return { text: `Blocked by the agent guard: ${BLOCK_REASONS[code] || code}`, tone: "blocked" };
  }
  // agent_guard.py records "status=200" for a call, "<ExceptionType>[ status=NNN]" for a failure
  const status = outcome.match(/status=(\d{3})/)?.[1];
  if (step.action === "error") {
    if (status === "401") return { text: "Failed: the service rejected the user's sign-in (HTTP 401)", tone: "failed" };
    if (status === "403") return { text: "Failed: the user lacks permission (HTTP 403)", tone: "failed" };
    if (status === "404") return { text: "Failed: not found in this workspace (HTTP 404)", tone: "failed" };
    if (status) return { text: `Failed: HTTP ${status}`, tone: "failed" };
    return { text: `Failed: the service could not be reached (${outcome || "error"})`, tone: "failed" };
  }
  return { text: status ? `OK (HTTP ${status})` : outcome || "done", tone: "ok" };
}

export function TraceTable({ steps }: { steps: TraceStep[] }) {
  if (steps.length === 0) return <p className="text-sm text-gray-500">No steps were recorded.</p>;
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="text-left text-xs uppercase text-gray-500">
          <th className="py-2">#</th>
          <th className="py-2">Agent</th>
          <th className="py-2">Call</th>
          <th className="py-2">Outcome</th>
          <th className="py-2 text-right">Time</th>
        </tr>
      </thead>
      <tbody>
        {[...steps].sort((a, b) => a.step_index - b.step_index).map((step) => {
          const outcome = describeOutcome(step);
          return (
            <tr key={step.id} className={`border-t border-gray-100 ${outcome.tone === "blocked" ? "bg-red-50" : ""}`}>
              <td className="py-2 text-gray-500">{step.step_index + 1}</td>
              <td className="py-2 text-gray-800">{step.agent_name.replace(/_/g, " ")}</td>
              <td className="py-2 font-mono text-xs text-gray-600">{step.input_summary}</td>
              <td className="py-2">
                {outcome.tone === "blocked" ? <Badge className="bg-red-100 text-red-800">{outcome.text}</Badge>
                  : outcome.tone === "failed" ? <span className="text-red-700">{outcome.text}</span>
                  : <span className="text-gray-700">{outcome.text}</span>}
              </td>
              <td className="py-2 text-right text-xs text-gray-500">{step.duration_ms} ms</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
