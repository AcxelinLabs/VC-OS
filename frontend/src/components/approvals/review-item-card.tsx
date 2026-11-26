"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { approvalApi, describeError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { canDecide, decisionLabels, reviewItemCodes } from "@/lib/guardrails";
import type { ReviewItem } from "@/types";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { CodeBadges } from "@/components/shared/code-badges";

function priorityLabel(p: number) {
  if (p <= 1) return { label: "Urgent", cls: "bg-red-50 text-red-700" };
  if (p <= 2) return { label: "High", cls: "bg-orange-50 text-orange-700" };
  if (p <= 3) return { label: "Medium", cls: "bg-yellow-50 text-yellow-700" };
  return { label: "Low", cls: "bg-gray-100 text-gray-600" };
}

export function ReviewItemCard({ item }: { item: ReviewItem }) {
  const qc = useQueryClient();
  const { user } = useAuth();
  const [comment, setComment] = useState("");
  const labels = decisionLabels(item.action_type, item.entity_type);
  const codes = reviewItemCodes(item.context_json);
  const prio = priorityLabel(item.priority);
  const mayDecide = canDecide(item, user?.roles || []);

  const decide = useMutation({
    mutationFn: (kind: "approve" | "reject") =>
      kind === "approve" ? approvalApi.approve(item.id, comment || undefined) : approvalApi.reject(item.id, comment || undefined),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["queue"] }),
  });

  return (
    <Card>
      <CardContent>
        <div className="flex flex-wrap items-center gap-2">
          <h3 className="font-semibold text-gray-900">{item.title}</h3>
          <Badge className={prio.cls}>{prio.label}</Badge>
          {item.action_type === "document_quarantine" && <Badge className="bg-red-50 text-red-700">Admin only</Badge>}
        </div>
        <p className="mt-1 text-sm text-gray-600">{item.description}</p>
        {item.action_type === "publish_memo" && (
          <Link href={`/memos/${item.entity_id}`} className="mt-1 inline-block text-sm font-medium text-brand-700 hover:underline">
            Read the memo before deciding
          </Link>
        )}
        {codes.length > 0 && <CodeBadges codes={codes} className="mt-2" />}
        <p className="mt-2 text-xs text-gray-400">
          Requested by {item.requested_by} · {new Date(item.created_at).toLocaleString()}
        </p>

        {item.status === "pending" && mayDecide && (
          <div className="mt-4 space-y-2">
            {labels.help && <p className="text-xs text-gray-500">{labels.help}</p>}
            <div className="flex flex-wrap items-center gap-3">
              <label className="sr-only" htmlFor={`comment-${item.id}`}>Comment</label>
              <input
                id={`comment-${item.id}`}
                type="text"
                placeholder="Add a comment (optional)…"
                className="min-w-[12rem] flex-1 rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
              />
              <button
                onClick={() => decide.mutate("approve")}
                disabled={decide.isPending}
                className="rounded-md bg-green-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
              >
                {labels.approve}
              </button>
              <button
                onClick={() => decide.mutate("reject")}
                disabled={decide.isPending}
                className="rounded-md bg-red-600 px-4 py-1.5 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
              >
                {labels.reject}
              </button>
            </div>
            {decide.isPending && <p role="status" className="text-xs text-gray-500">Saving decision…</p>}
            {decide.isError && <p role="alert" className="text-sm text-red-700">{describeError(decide.error)}</p>}
          </div>
        )}
        {item.status === "pending" && !mayDecide && (
          <p className="mt-3 text-xs text-gray-500">
            Waiting for a reviewer with the {item.assigned_roles.join(" or ")} role.
          </p>
        )}
        {item.status !== "pending" && (
          <div className="mt-3">
            <Badge className={item.status === "approved" ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}>
              {item.status}
            </Badge>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
