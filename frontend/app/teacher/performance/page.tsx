"use client";

import { BarChart3, Target } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, Stat, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { Intervention } from "@/lib/types";
import { useResource } from "@/lib/useResource";

interface PerformancePayload {
  by_assessment: Array<{
    assessment_id: string;
    title: string;
    topic: string | null;
    average_percentage: number;
    submissions: number;
  }>;
  mastery_distribution: Record<string, number>;
  learners_needing_support: number;
  adaptive_policy?: {
    foundational_below: number;
    guided_below: number;
    base_ema_alpha: number;
    quality_weight: string;
    repeat_discount: string;
    initial_score: string;
  };
}

export default function TeacherPerformancePage() {
  const performance = useResource<PerformancePayload>(() => api("/classroom/performance"));
  const interventions = useResource<Intervention[]>(() => api("/interventions"));

  async function dismiss(id: string) {
    await api(`/interventions/${id}`, { method: "PATCH", body: { status: "dismissed" } });
    interventions.reload();
  }

  return (
    <>
      <PageHeader
        title="Performance"
        description="Built from real submissions. Nothing on this page is estimated."
      />

      {performance.loading ? <Card><LoadingBlock label="Calculating performance" /></Card> : null}
      {performance.error ? <ErrorState message={performance.error} onRetry={performance.reload} /> : null}

      {performance.data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label="Foundational" value={performance.data.mastery_distribution.foundational ?? 0} tone="danger" />
            <Stat label="Guided" value={performance.data.mastery_distribution.guided ?? 0} />
            <Stat label="Advanced" value={performance.data.mastery_distribution.advanced ?? 0} />
            <Stat
              label="Need support"
              value={performance.data.learners_needing_support}
              tone={performance.data.learners_needing_support > 0 ? "danger" : "neutral"}
            />
          </div>

          {performance.data.adaptive_policy ? (
            <Card>
              <CardHeader title="How mastery is calculated" description="Transparent, configurable rules; recommendations support teacher judgement and are not diagnoses." />
              <CardBody className="grid gap-2 text-sm sm:grid-cols-2">
                <p>Foundational below {Math.round(performance.data.adaptive_policy.foundational_below * 100)}%; guided below {Math.round(performance.data.adaptive_policy.guided_below * 100)}%.</p>
                <p>Base EMA alpha: {performance.data.adaptive_policy.base_ema_alpha}.</p>
                <p>{performance.data.adaptive_policy.quality_weight}.</p>
                <p>{performance.data.adaptive_policy.repeat_discount}.</p>
                <p className="sm:col-span-2">{performance.data.adaptive_policy.initial_score}.</p>
              </CardBody>
            </Card>
          ) : null}

          <Card>
            <CardHeader title="Assessment averages" description="Average percentage per assessment." />
            <CardBody>
              {performance.data.by_assessment.length === 0 ? (
                <EmptyState
                  icon={<BarChart3 className="h-8 w-8" aria-hidden />}
                  title="No submissions yet"
                  description="Averages appear once learners submit an assessment."
                />
              ) : (
                <TableWrap>
                  <thead>
                    <tr>
                      <Th>Assessment</Th>
                      <Th>Topic</Th>
                      <Th>Submissions</Th>
                      <Th>Average</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {performance.data.by_assessment.map((row) => (
                      <tr key={row.assessment_id}>
                        <Td className="font-medium">{row.title}</Td>
                        <Td>{row.topic ?? "—"}</Td>
                        <Td>{row.submissions}</Td>
                        <Td>
                          <div className="w-40">
                            <Progress
                              value={row.average_percentage}
                              tone={row.average_percentage < 40 ? "warning" : row.average_percentage >= 70 ? "success" : "brand"}
                            />
                          </div>
                          <span className="text-xs text-muted">{row.average_percentage}%</span>
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </TableWrap>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader
              title="Intervention recommendations"
              description="Created by the mastery rules. You decide what to do — ATHENA never acts on its own."
            />
            <CardBody>
              {!interventions.data || interventions.data.length === 0 ? (
                <EmptyState icon={<Target className="h-8 w-8" aria-hidden />} title="No open recommendations" />
              ) : (
                <ul className="divide-y divide-line">
                  {interventions.data.map((item) => (
                    <li key={item.id} className="py-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-medium text-ink">
                            {item.student_name ?? "Learner"} · {item.topic}
                          </p>
                          <p className="mt-1 text-sm text-muted">{item.rationale}</p>
                          {item.status === "actioned" && item.payload?.reteach_version_id ? (
                            <p className="mt-1 text-xs text-success-600">
                              A simpler explanation version was generated.
                            </p>
                          ) : null}
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge tone={item.status === "open" ? "warning" : item.status === "actioned" ? "success" : "neutral"}>
                            {item.status}
                          </Badge>
                          {item.status === "open" ? (
                            <button
                              type="button"
                              onClick={() => void dismiss(item.id)}
                              className="text-xs underline"
                            >
                              Dismiss
                            </button>
                          ) : null}
                        </div>
                      </div>
                      <Link
                        href={`/teacher/lessons?student=${item.student_id}`}
                        className="mt-1 inline-block text-xs font-medium text-brand-700 underline"
                      >
                        Generate a re-teach
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      ) : null}
    </>
  );
}
