"use client";

import { BarChart3, TrendingDown, TrendingUp } from "lucide-react";
import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import type { MasteryRecord, Recommendation } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, percent } from "@/lib/utils";

interface MasteryPayload {
  student_id: string;
  records: MasteryRecord[];
  recommendations: Recommendation[];
  thresholds: { foundational_below: number; guided_below: number };
}

export default function ProgressPage() {
  const { data, loading, error, reload } = useResource<MasteryPayload>(() => api("/mastery"));

  const chartData = React.useMemo(
    () =>
      (data?.records ?? []).map((record) => ({
        topic: record.topic.length > 22 ? `${record.topic.slice(0, 22)}â€¦` : record.topic,
        mastery: Math.round(record.mastery_score * 100),
        level: record.level,
      })),
    [data],
  );

  const average = data?.records.length
    ? data.records.reduce((sum, record) => sum + record.mastery_score, 0) / data.records.length
    : null;

  return (
    <>
      <PageHeader
        title="My progress"
        description="Mastery is calculated from your own answers, topic by topic. It is never used to label you."
      />

      {loading ? <Card><LoadingBlock label="Loading your progress" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat label="Topics tracked" value={data.records.length} />
            <Stat label="Average mastery" value={average === null ? "â€”" : percent(average)} />
            <Stat
              label="Topics to revisit"
              value={data.records.filter((r) => r.level === "foundational").length}
              tone={data.records.some((r) => r.level === "foundational") ? "danger" : "neutral"}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader
                title="Mastery by topic"
                description="0â€“39% foundational Â· 40â€“69% guided practice Â· 70%+ advanced"
              />
              <CardBody>
                {chartData.length === 0 ? (
                  <EmptyState
                    icon={<BarChart3 className="h-8 w-8" aria-hidden />}
                    title="No results yet"
                    description="Complete a lesson assessment and your progress will appear here."
                  />
                ) : (
                  <div className="h-72 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 8, left: -16 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e3e7ef" />
                        <XAxis dataKey="topic" tick={{ fontSize: 11 }} interval={0} angle={-18} textAnchor="end" height={64} />
                        <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} unit="%" />
                        <Tooltip
                          formatter={((value: unknown) => [`${value}%`, "Mastery"]) as never}
                          contentStyle={{ borderRadius: 8, fontSize: 12 }}
                        />
                        <Bar dataKey="mastery" radius={[4, 4, 0, 0]}>
                          {chartData.map((entry) => (
                            <Cell
                              key={entry.topic}
                              fill={
                                entry.level === "foundational"
                                  ? "#b45309"
                                  : entry.level === "advanced"
                                    ? "#15803d"
                                    : "#4f46e5"
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHeader title="Topic detail" description="Every row is explainable from your answers." />
              <CardBody>
                {data.records.length === 0 ? (
                  <p className="text-sm text-muted">Nothing recorded yet.</p>
                ) : (
                  <ul className="divide-y divide-line">
                    {data.records.map((record) => (
                      <li key={`${record.subject}-${record.topic}`} className="py-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-sm font-medium text-ink">{record.topic}</p>
                          <div className="flex items-center gap-2">
                            <Badge
                              tone={
                                record.level === "foundational"
                                  ? "warning"
                                  : record.level === "advanced"
                                    ? "success"
                                    : "info"
                              }
                            >
                              {record.level}
                            </Badge>
                            {record.trend === "improving" ? (
                              <TrendingUp className="h-4 w-4 text-success-600" aria-label="improving" />
                            ) : record.trend === "declining" ? (
                              <TrendingDown className="h-4 w-4 text-danger-600" aria-label="declining" />
                            ) : null}
                          </div>
                        </div>
                        <div className="mt-2">
                          <Progress
                            value={record.mastery_score * 100}
                            tone={
                              record.level === "foundational"
                                ? "warning"
                                : record.level === "advanced"
                                  ? "success"
                                  : "brand"
                            }
                          />
                        </div>
                        <p className="mt-1 text-xs text-muted">
                          {record.attempts} attempt(s) Â· next review {dateLabel(record.next_review_at)}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Recommended next steps" />
            <CardBody>
              <ul className="space-y-2">
                {data.recommendations.map((item, index) => (
                  <li key={index} className="rounded-lg border border-line p-3">
                    <p className="text-sm font-medium text-ink">{item.message}</p>
                    <p className="mt-0.5 text-xs text-muted">{item.reason}</p>
                  </li>
                ))}
              </ul>
            </CardBody>
          </Card>
        </div>
      ) : null}
    </>
  );
}

