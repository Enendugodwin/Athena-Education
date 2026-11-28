"use client";

import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  Headphones,
  Languages,
  Sparkles,
  Target,
  TrendingUp,
} from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { MasteryRecord, Recommendation, StudentRecord } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, percent } from "@/lib/utils";

interface DashboardPayload {
  student: StudentRecord;
  lessons: Array<{
    lesson_id: string;
    title: string;
    subject: string;
    grade_level: string;
    source_language: string;
    due_date: string | null;
    status: string;
  }>;
  mastery: MasteryRecord[];
  recent_submissions: Array<{
    id: string;
    assessment_id: string;
    percentage: number | null;
    status: string;
    created_at: string;
  }>;
  recommendations: Recommendation[];
}

export default function StudentDashboard() {
  const { me } = useAuth();
  const { data, loading, error, reload } = useResource<DashboardPayload>(() =>
    api<DashboardPayload>("/dashboard/student"),
  );

  const greeting = React.useMemo(() => {
    const hour = new Date().getHours();
    if (hour < 12) return "Good morning";
    if (hour < 17) return "Good afternoon";
    return "Good evening";
  }, []);

  const averageMastery = React.useMemo(() => {
    if (!data?.mastery.length) return null;
    return data.mastery.reduce((sum, record) => sum + record.mastery_score, 0) / data.mastery.length;
  }, [data]);

  const firstName = me?.user.full_name.split(" ")[0] ?? "";

  return (
    <>
      <PageHeader
        title={`${greeting}, ${firstName}`}
        description="Your lessons, your progress and what to work on next."
        actions={
          <ButtonLink href="/student/lessons">
            <BookOpen className="h-4 w-4" aria-hidden />
            Go to my lessons
          </ButtonLink>
        }
      />

      {loading ? <Card><LoadingBlock label="Loading your dashboard" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Lessons assigned" value={data.lessons.length} hint="Published and available to you" />
            <Stat
              label="Topics tracked"
              value={data.mastery.length}
              hint="Mastery updates after each assessment"
            />
            <Stat
              label="Average mastery"
              value={averageMastery === null ? "â€”" : percent(averageMastery)}
              tone={averageMastery !== null && averageMastery < 0.4 ? "danger" : "neutral"}
            />
            <Stat
              label="Assessments taken"
              value={data.recent_submissions.length}
              hint="Most recent attempts"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="lg:col-span-2 space-y-6">
              <Card>
                <CardHeader
                  title="What to do next"
                  description="Built from your own results. Nothing here is guessed."
                  action={<Badge tone="brand"><Sparkles className="h-3.5 w-3.5" aria-hidden />Personalised</Badge>}
                />
                <CardBody>
                  {data.recommendations.length === 0 ? (
                    <EmptyState title="Nothing to work on yet" description="Complete a lesson and its check questions to get recommendations." />
                  ) : (
                    <ul className="space-y-3">
                      {data.recommendations.slice(0, 4).map((item, index) => (
                        <li
                          key={`${item.kind}-${item.topic}-${index}`}
                          className="flex items-start gap-3 rounded-lg border border-line p-3"
                        >
                          <span className="mt-0.5 text-brand-700">
                            {item.kind === "reteach" ? (
                              <Target className="h-4 w-4" aria-hidden />
                            ) : item.kind === "extend" ? (
                              <TrendingUp className="h-4 w-4" aria-hidden />
                            ) : (
                              <CalendarClock className="h-4 w-4" aria-hidden />
                            )}
                          </span>
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-ink">{item.message}</p>
                            <p className="mt-0.5 text-xs text-muted">
                              {item.topic ? `${item.topic} Â· ` : ""}
                              {item.reason}
                            </p>
                          </div>
                          <Badge tone={item.priority === "high" ? "danger" : item.priority === "medium" ? "warning" : "neutral"}>
                            {item.priority}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>

              <Card>
                <CardHeader
                  title="My lessons"
                  description="Open a lesson to read, listen or use your symbol board."
                  action={
                    <Link href="/student/lessons" className="text-sm font-medium text-brand-700 underline">
                      View all
                    </Link>
                  }
                />
                <CardBody>
                  {data.lessons.length === 0 ? (
                    <EmptyState
                      title="No lessons yet"
                      description="When your teacher publishes and assigns a lesson it appears here."
                    />
                  ) : (
                    <ul className="divide-y divide-line">
                      {data.lessons.slice(0, 5).map((lesson) => (
                        <li key={lesson.lesson_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-ink">{lesson.title}</p>
                            <p className="text-xs text-muted">
                              {lesson.subject} Â· {lesson.grade_level}
                              {lesson.due_date ? ` Â· due ${dateLabel(lesson.due_date)}` : ""}
                            </p>
                          </div>
                          <ButtonLink
                            href={`/student/lessons/${lesson.lesson_id}`}
                            variant="secondary"
                            size="sm"
                          >
                            Open <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                          </ButtonLink>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>
            </div>

            <div className="space-y-6">
              <Card>
                <CardHeader title="My language" description="Lessons open in the language you choose." />
                <CardBody>
                  <p className="flex items-center gap-2 text-sm text-ink">
                    <Languages className="h-4 w-4 text-brand-700" aria-hidden />
                    {data.student.preferred_language.toUpperCase()}
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    If a translation is not approved yet, ATHENA shows the original language and
                    tells you so.
                  </p>
                  <Link
                    href="/student/accessibility"
                    className="mt-3 inline-block text-sm font-medium text-brand-700 underline"
                  >
                    Change language and accessibility
                  </Link>
                </CardBody>
              </Card>

              <Card>
                <CardHeader title="Offline study" description="Download lessons before you lose signal." />
                <CardBody>
                  <p className="text-sm text-muted">
                    Downloaded lessons stay on this device. Anything you submit offline syncs
                    automatically â€” and ATHENA only says â€œsyncedâ€ once the server confirms it.
                  </p>
                  <div className="mt-3">
                    <ButtonLink href="/student/offline" variant="secondary" size="sm">
                      <Headphones className="h-3.5 w-3.5" aria-hidden /> Manage downloads
                    </ButtonLink>
                  </div>
                </CardBody>
              </Card>

              <Card>
                <CardHeader title="Topic mastery" />
                <CardBody>
                  {data.mastery.length === 0 ? (
                    <p className="text-sm text-muted">No topic results yet.</p>
                  ) : (
                    <ul className="space-y-4">
                      {data.mastery.slice(0, 5).map((record) => (
                        <li key={`${record.subject}-${record.topic}`}>
                          <Progress
                            value={record.mastery_score * 100}
                            label={`${record.topic} (${record.level})`}
                            tone={
                              record.level === "foundational"
                                ? "warning"
                                : record.level === "advanced"
                                  ? "success"
                                  : "brand"
                            }
                          />
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}

