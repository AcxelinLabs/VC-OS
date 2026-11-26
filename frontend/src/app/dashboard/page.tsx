"use client";

import { useQuery } from "@tanstack/react-query";
import { portfolioApi, approvalApi, startupApi } from "@/lib/api";
import { formatCurrency, scoreColor, severityColor } from "@/lib/utils";
import { StatCard } from "@/components/ui/stat-card";
import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import Link from "next/link";
import { UsageCard } from "@/components/usage/usage-card";

export default function DashboardPage() {
  const pipeline = useQuery({ queryKey: ["pipeline"], queryFn: () => startupApi.list() });
  const health = useQuery({ queryKey: ["portfolioHealth"], queryFn: portfolioApi.health });
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: portfolioApi.alerts });
  const queue = useQuery({ queryKey: ["queue"], queryFn: () => approvalApi.queue("pending") });

  const startups = pipeline.data?.items || [];
  const healthScores = health.data || [];
  const activeAlerts = (alerts.data || []).filter((a: any) => !a.acknowledged);
  const pendingApprovals = (queue.data || []).filter((i: any) => i.status === "pending");

  const avgScore = healthScores.length
    ? (healthScores.reduce((s: number, h: any) => s + (h.overall_score || 0), 0) / healthScores.length).toFixed(0)
    : "—";

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>

      {/* Stats row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard title="Pipeline Startups" value={startups.length} subtitle="Active deals" />
        <StatCard title="Avg Portfolio Health" value={avgScore} subtitle="Score out of 100" />
        <StatCard
          title="Active Alerts"
          value={activeAlerts.length}
          subtitle={activeAlerts.length > 3 ? "Needs attention" : "Looking good"}
          trend={activeAlerts.length > 3 ? "down" : "up"}
        />
        <StatCard title="Pending Approvals" value={pendingApprovals.length} subtitle="Awaiting review" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Top pipeline */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-gray-900">Top Pipeline</h2>
              <Link href="/startups" className="text-sm text-brand-600 hover:underline">
                View all
              </Link>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-100 text-left text-xs text-gray-500">
                  <th className="px-6 py-2 font-medium">Startup</th>
                  <th className="px-6 py-2 font-medium">Score</th>
                  <th className="px-6 py-2 font-medium">Recommendation</th>
                </tr>
              </thead>
              <tbody>
                {startups.slice(0, 5).map((s: any) => (
                  <tr key={s.startup?.id || s.id} className="border-b border-gray-50">
                    <td className="px-6 py-3 font-medium">{s.startup?.name || s.name}</td>
                    <td className={`px-6 py-3 font-semibold ${scoreColor(s.composite_score || 0)}`}>
                      {s.composite_score?.toFixed(0) || "—"}
                    </td>
                    <td className="px-6 py-3">
                      <Badge className={`${s.recommendation === "advance" ? "bg-green-50 text-green-700" : s.recommendation === "watch" ? "bg-yellow-50 text-yellow-700" : "bg-red-50 text-red-700"}`}>
                        {s.recommendation || "—"}
                      </Badge>
                    </td>
                  </tr>
                ))}
                {startups.length === 0 && (
                  <tr><td colSpan={3} className="px-6 py-8 text-center text-gray-400">No startups in pipeline</td></tr>
                )}
              </tbody>
            </table>
          </CardContent>
        </Card>

        {/* Recent alerts */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-gray-900">Recent Alerts</h2>
              <Link href="/portfolio" className="text-sm text-brand-600 hover:underline">
                View all
              </Link>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {activeAlerts.slice(0, 5).map((alert: any) => (
              <div key={alert.id} className="flex items-start gap-3">
                <Badge className={severityColor(alert.severity)} variant="outline">
                  {alert.severity}
                </Badge>
                <div>
                  <p className="text-sm font-medium text-gray-900">{alert.title}</p>
                  <p className="text-xs text-gray-500">{alert.description?.slice(0, 100)}</p>
                </div>
              </div>
            ))}
            {activeAlerts.length === 0 && (
              <p className="py-4 text-center text-sm text-gray-400">No active alerts</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* F19-NR-20: the tenant's AI cost (rendered for admins only) */}
      <UsageCard />
    </div>
  );
}
