"use client";

import { Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import { describeError, workflowApi } from "@/lib/api";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ErrorState, LoadingState, RequireRole } from "@/components/shared/states";
import { WorkflowForm, WORKFLOWS } from "@/components/workflows/workflow-form";
import { TraceTable } from "@/components/workflows/trace-table";
import type { WorkflowType } from "@/types";

const STATUS: Record<string, string> = {
  completed: "bg-green-50 text-green-700",
  failed: "bg-red-50 text-red-700",
  running: "bg-blue-50 text-blue-700",
  pending: "bg-gray-100 text-gray-700",
  cancelled: "bg-gray-100 text-gray-700",
};

function WorkflowResult({ id }: { id: string }) {
  const status = useQuery({
    queryKey: ["workflow", id],
    queryFn: () => workflowApi.status(id),
    refetchInterval: (q) => (q.state.data && ["pending", "running"].includes(q.state.data.status) ? 2000 : false),
  });
  const trace = useQuery({
    queryKey: ["workflow-trace", id, status.data?.status],
    queryFn: () => workflowApi.trace(id),
    enabled: !!status.data,
  });
  if (status.isLoading) return <LoadingState label="Loading the workflow…" />;
  if (status.isError) return <ErrorState error={status.error} onRetry={() => status.refetch()} />;
  const wf = status.data!;
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold text-gray-900">{WORKFLOWS[wf.workflow_type as WorkflowType]?.label || wf.workflow_type}</h2>
          <Badge className={STATUS[wf.status] || "bg-gray-100 text-gray-700"}>{wf.status}</Badge>
          <span className="font-mono text-xs text-gray-500">{wf.id}</span>
        </div>
        {wf.error && <p role="alert" className="mt-2 text-sm text-red-700">{wf.error.startsWith("blocked by agent guard")
          ? `Stopped by the agent guard (${wf.error.split(": ")[1]?.replace(/_/g, " ")}). Nothing outside this workflow's allowed calls was executed.`
          : wf.error}</p>}
      </CardHeader>
      <CardContent>
        <h3 className="mb-2 text-sm font-medium text-gray-700">Execution trace</h3>
        {trace.isLoading ? <LoadingState label="Loading the trace…" />
          : trace.isError ? <ErrorState error={trace.error} onRetry={() => trace.refetch()} />
          : <TraceTable steps={trace.data || []} />}
      </CardContent>
    </Card>
  );
}

function WorkflowsInner() {
  const router = useRouter();
  const params = useSearchParams();
  const current = params.get("id");
  const run = useMutation({
    mutationFn: workflowApi.run,
    onSuccess: (wf) => router.push(`/workflows?id=${wf.id}`),
  });
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Agent workflows</h1>
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold text-gray-900">Run a workflow</h2>
          <p className="mt-1 text-sm text-gray-500">
            Agents act with your permissions and may only call the services allowed for the chosen workflow;
            approving, publishing, sending, deleting and exporting are never done by an agent.
          </p>
        </CardHeader>
        <CardContent>
          <WorkflowForm busy={run.isPending} onSubmit={(req) => run.mutate(req)} />
          {run.isError && <p role="alert" className="mt-3 text-sm text-red-700">{describeError(run.error)}</p>}
        </CardContent>
      </Card>
      {current && <WorkflowResult id={current} />}
    </div>
  );
}

export default function WorkflowsPage() {
  return (
    <RequireRole>
      <Suspense fallback={<LoadingState />}>
        <WorkflowsInner />
      </Suspense>
    </RequireRole>
  );
}
