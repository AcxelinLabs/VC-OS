"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { startupApi, financialApi, riskApi } from "@/lib/api";
import { formatCurrency, formatPercent, severityColor, scoreColor } from "@/lib/utils";
import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { StatCard } from "@/components/ui/stat-card";
import { Badge } from "@/components/ui/badge";

export default function StartupDetailPage() {
  const { id } = useParams<{ id: string }>();

  const startup = useQuery({ queryKey: ["startup", id], queryFn: () => startupApi.get(id) });
  const kpis = useQuery({ queryKey: ["kpis", id], queryFn: () => financialApi.kpis(id) });
  const anomalies = useQuery({ queryKey: ["anomalies", id], queryFn: () => financialApi.anomalies(id) });
  const flags = useQuery({ queryKey: ["riskFlags", id], queryFn: () => riskApi.flags(id) });

  const s = startup.data;
  const k = kpis.data;
  const riskFlags = flags.data || [];
  const anomalyList = anomalies.data || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">{s?.name || "Loading..."}</h1>
        {s && (
          <p className="mt-1 text-sm text-gray-500">
            {s.sector} &middot; {s.stage} &middot; {s.geo}
          </p>
        )}
      </div>

      {/* KPI grid */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard title="ARR" value={formatCurrency(k?.kpis?.arr)} />
        <StatCard title="Burn Rate" value={formatCurrency(k?.kpis?.burn_rate)} subtitle="/month" />
        <StatCard title="Runway" value={k?.kpis?.runway_months ? `${k.kpis.runway_months.toFixed(0)} mo` : "N/A"} />
        <StatCard title="LTV/CAC" value={k?.kpis?.ltv_cac_ratio?.toFixed(1) || "N/A"} />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Risk flags */}
        <Card>
          <CardHeader>
            <h2 className="text-base font-semibold text-gray-900">
              Risk Flags ({riskFlags.length})
            </h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {riskFlags.map((f: any) => (
              <div key={f.id} className="flex items-start gap-3 rounded-lg border p-3">
                <Badge className={severityColor(f.severity)} variant="outline">
                  {f.severity}
                </Badge>
                <div>
                  <p className="text-sm font-medium">{f.title}</p>
                  <p className="text-xs text-gray-500">{f.description?.slice(0, 150)}</p>
                  {f.remediation && (
                    <p className="mt-1 text-xs text-brand-600">{f.remediation}</p>
                  )}
                </div>
              </div>
            ))}
            {riskFlags.length === 0 && (
              <p className="py-4 text-center text-sm text-gray-400">No risk flags</p>
            )}
          </CardContent>
        </Card>

        {/* Anomalies */}
        <Card>
          <CardHeader>
            <h2 className="text-base font-semibold text-gray-900">
              Financial Anomalies ({anomalyList.length})
            </h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {anomalyList.map((a: any) => (
              <div key={a.id} className="flex items-start gap-3 rounded-lg border p-3">
                <Badge className={severityColor(a.severity)} variant="outline">
                  {a.severity}
                </Badge>
                <div>
                  <p className="text-sm font-medium">{a.anomaly_type?.replace(/_/g, " ")}</p>
                  <p className="text-xs text-gray-500">{a.description}</p>
                </div>
              </div>
            ))}
            {anomalyList.length === 0 && (
              <p className="py-4 text-center text-sm text-gray-400">No anomalies detected</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
