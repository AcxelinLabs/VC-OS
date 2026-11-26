"use client";

import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { portfolioApi } from "@/lib/api";
import { scoreColor, severityColor } from "@/lib/utils";
import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

export default function PortfolioPage() {
  const qc = useQueryClient();
  const health = useQuery({ queryKey: ["portfolioHealth"], queryFn: portfolioApi.health });
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: portfolioApi.alerts });

  const ackMut = useMutation({
    mutationFn: ({ startupId, alertId }: { startupId: string; alertId: string }) =>
      portfolioApi.acknowledge(startupId, alertId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts"] }),
  });

  const scores = health.data || [];
  const alertList = alerts.data || [];
  const activeAlerts = alertList.filter((a: any) => !a.acknowledged);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Portfolio Health</h1>

      {/* Health scores table */}
      <Card>
        <CardHeader>
          <h2 className="text-base font-semibold text-gray-900">Company Health Scores</h2>
        </CardHeader>
        <CardContent className="p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 text-left text-xs uppercase text-gray-500">
                <th className="px-6 py-3 font-medium">Company</th>
                <th className="px-6 py-3 font-medium text-right">Overall</th>
                <th className="px-6 py-3 font-medium text-right">Financial</th>
                <th className="px-6 py-3 font-medium text-right">Growth</th>
                <th className="px-6 py-3 font-medium text-right">Team</th>
                <th className="px-6 py-3 font-medium text-right">Market</th>
              </tr>
            </thead>
            <tbody>
              {scores.map((h: any) => (
                <tr key={h.startup_id} className="border-b border-gray-50">
                  <td className="px-6 py-3 font-medium">{h.startup_name || h.startup_id}</td>
                  <td className={`px-6 py-3 text-right font-bold ${scoreColor(h.overall_score)}`}>
                    {h.overall_score?.toFixed(0)}
                  </td>
                  <td className="px-6 py-3 text-right text-gray-600">
                    {h.dimensions?.financial_health?.toFixed(0) || "—"}
                  </td>
                  <td className="px-6 py-3 text-right text-gray-600">
                    {h.dimensions?.growth_trajectory?.toFixed(0) || "—"}
                  </td>
                  <td className="px-6 py-3 text-right text-gray-600">
                    {h.dimensions?.team_stability?.toFixed(0) || "—"}
                  </td>
                  <td className="px-6 py-3 text-right text-gray-600">
                    {h.dimensions?.market_position?.toFixed(0) || "—"}
                  </td>
                </tr>
              ))}
              {scores.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-6 py-8 text-center text-gray-400">
                    No portfolio companies being monitored
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Alerts */}
      <Card>
        <CardHeader>
          <h2 className="text-base font-semibold text-gray-900">
            Active Alerts ({activeAlerts.length})
          </h2>
        </CardHeader>
        <CardContent className="space-y-3">
          {activeAlerts.map((alert: any) => (
            <div key={alert.id} className="flex items-start justify-between rounded-lg border p-4">
              <div className="flex items-start gap-3">
                <Badge className={severityColor(alert.severity)} variant="outline">
                  {alert.severity}
                </Badge>
                <div>
                  <p className="text-sm font-medium text-gray-900">{alert.title}</p>
                  <p className="text-xs text-gray-500">{alert.description}</p>
                  <p className="mt-1 text-xs text-gray-400">
                    {alert.alert_type?.replace(/_/g, " ")}
                  </p>
                </div>
              </div>
              <button
                onClick={() =>
                  ackMut.mutate({ startupId: alert.startup_id, alertId: alert.id })
                }
                disabled={ackMut.isPending}
                className="shrink-0 rounded-md border border-gray-300 px-3 py-1 text-xs text-gray-600 hover:bg-gray-50 disabled:opacity-50"
              >
                Acknowledge
              </button>
            </div>
          ))}
          {activeAlerts.length === 0 && (
            <p className="py-4 text-center text-sm text-gray-400">All clear — no active alerts</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
