"use client";

import { useQuery } from "@tanstack/react-query";
import { startupApi } from "@/lib/api";
import { scoreColor, recommendationColor } from "@/lib/utils";
import { Card, CardHeader, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import Link from "next/link";

export default function StartupsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["pipeline"],
    queryFn: () => startupApi.list(),
  });

  const startups = data?.items || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Deal Pipeline</h1>
      </div>

      <Card>
        <CardContent className="p-0">
          {isLoading ? (
            <div className="flex h-48 items-center justify-center text-gray-400">Loading...</div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-200 text-left text-xs uppercase text-gray-500">
                  <th className="px-6 py-3 font-medium">Startup</th>
                  <th className="px-6 py-3 font-medium">Sector</th>
                  <th className="px-6 py-3 font-medium">Stage</th>
                  <th className="px-6 py-3 font-medium">Geo</th>
                  <th className="px-6 py-3 font-medium text-right">Score</th>
                  <th className="px-6 py-3 font-medium">Rec.</th>
                </tr>
              </thead>
              <tbody>
                {startups.map((row: any) => {
                  const s = row.startup || row;
                  return (
                    <tr key={s.id} className="border-b border-gray-50 hover:bg-gray-50 transition-colors">
                      <td className="px-6 py-4">
                        <Link href={`/startups/${s.id}`} className="font-medium text-brand-600 hover:underline">
                          {s.name}
                        </Link>
                      </td>
                      <td className="px-6 py-4 text-gray-600">{s.sector}</td>
                      <td className="px-6 py-4 text-gray-600">{s.stage}</td>
                      <td className="px-6 py-4 text-gray-600">{s.geo}</td>
                      <td className={`px-6 py-4 text-right font-semibold ${scoreColor(row.composite_score || 0)}`}>
                        {row.composite_score?.toFixed(0) || "—"}
                      </td>
                      <td className="px-6 py-4">
                        <Badge className={recommendationColor(row.recommendation || "")}>
                          {row.recommendation || "unscored"}
                        </Badge>
                      </td>
                    </tr>
                  );
                })}
                {startups.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-6 py-12 text-center text-gray-400">
                      No startups in pipeline yet. Upload a pitch deck to get started.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
