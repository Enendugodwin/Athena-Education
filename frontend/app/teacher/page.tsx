"use client";

import { BookOpen, CalendarCheck, ClipboardCheck, GraduationCap, Languages, Plus, Sparkles, Users } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { EvidenceCharts } from "@/components/evidence-charts";
import { Badge, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ClassRoom, Intervention, LessonSummary, StudentRecord } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, percent, statusTone } from "@/lib/utils";

interface PerformancePayload {
  by_assessment: Array<{ assessment_id: string; title: string; topic: string | null; average_percentage: number; submissions: number }>;
  mastery_distribution: Record<string, number>;
  learners_needing_support: number;
}
interface AttendanceSummary { enrolled: number; marked: number; unmarked: number; counts: Record<string, number> }

export default function TeacherDashboard() {
  const { me } = useAuth();
  const lessons = useResource<LessonSummary[]>(() => api("/lessons"));
  const classes = useResource<ClassRoom[]>(() => api("/classes"));
  const students = useResource<StudentRecord[]>(() => api("/students"));
  const performance = useResource<PerformancePayload>(() => api("/classroom/performance"));
  const interventions = useResource<Intervention[]>(() => api("/interventions?status=open"));
  const attendance = useResource<AttendanceSummary>(() => api("/attendance/summary"));

  const loaded = !lessons.loading && !classes.loading && !students.loading;

  return (
    <>
      <PageHeader
        title={`Welcome back, ${me?.user.full_name.split(" ")[0] ?? "teacher"}`}
        description="Create one lesson, then teach it in every language and every accessibility mode."
        actions={
          <>
            <ButtonLink href="/teacher/studio" variant="secondary">
              <Plus className="h-4 w-4" aria-hidden /> New lesson
            </ButtonLink>
            <ButtonLink href="/teacher/studio?mode=upload" variant="primary">
              <Sparkles className="h-4 w-4" aria-hidden /> Upload material
            </ButtonLink>
          </>
        }
      />

      {!loaded ? (
        <Card>
          <LoadingBlock label="Loading your teaching workspace" />
        </Card>
      ) : null}

      {lessons.error ? <ErrorState message={lessons.error} onRetry={lessons.reload} /> : null}

      {loaded ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            <Stat label="My lessons" value={lessons.data?.length ?? 0} hint={`${lessons.data?.filter((l) => l.status === "published").length ?? 0} published`} />
            <Stat label="Classes" value={classes.data?.length ?? 0} hint="Assigned to you" />
            <Stat label="Learners" value={students.data?.length ?? 0} hint="In your school" />
            <Stat
              label="Need support"
              value={performance.data?.learners_needing_support ?? 0}
              tone={(performance.data?.learners_needing_support ?? 0) > 0 ? "danger" : "neutral"}
              hint="Below the foundational threshold"
            />
            <Stat
              label="Attendance unmarked"
              value={attendance.data?.unmarked ?? "—"}
              hint="Today · not assumed absent"
              tone={(attendance.data?.unmarked ?? 0) > 0 ? "warning" : "neutral"}
            />
          </div>

          <EvidenceCharts />

          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-6 lg:col-span-2">
              <Card>
                <CardHeader
                  title="Recent lessons"
                  description="Drafts need approval before they can be published."
                  action={
                    <Link href="/teacher/lessons" className="text-sm font-medium text-brand-700 underline">
                      View all
                    </Link>
                  }
                />
                <CardBody>
                  {!lessons.data || lessons.data.length === 0 ? (
                    <EmptyState
                      icon={<BookOpen className="h-8 w-8" aria-hidden />}
                      title="No lessons yet"
                      description="Generate a lesson from a topic, or upload a PDF, DOCX, PPTX or text file you already teach."
                      action={<ButtonLink href="/teacher/studio">Create your first lesson</ButtonLink>}
                    />
                  ) : (
                    <ul className="divide-y divide-line">
                      {lessons.data.slice(0, 6).map((lesson) => (
                        <li key={lesson.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                          <div className="min-w-0">
                            <Link href={`/teacher/lessons/${lesson.id}`} className="text-sm font-medium text-ink underline-offset-2 hover:underline">
                              {lesson.title}
                            </Link>
                            <p className="text-xs text-muted">
                              {lesson.subject} · {lesson.grade_level} · v{lesson.version ?? "—"} ·{" "}
                              {lesson.translation_count} translation(s)
                            </p>
                          </div>
                          <Badge tone={statusTone(lesson.status)}>{lesson.status.replace("_", " ")}</Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>

              <Card>
                <CardHeader
                  title="Class performance"
                  description="Averages come from real submitted assessments."
                  action={
                    <Link href="/teacher/performance" className="text-sm font-medium text-brand-700 underline">
                      Details
                    </Link>
                  }
                />
                <CardBody>
                  {!performance.data?.by_assessment.length ? (
                    <p className="text-sm text-muted">No assessments have been submitted yet.</p>
                  ) : (
                    <ul className="divide-y divide-line">
                      {performance.data.by_assessment.slice(0, 5).map((row) => (
                        <li key={row.assessment_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                          <div>
                            <p className="text-sm font-medium text-ink">{row.title}</p>
                            <p className="text-xs text-muted">{row.submissions} submission(s)</p>
                          </div>
                          <Badge tone={row.average_percentage < 40 ? "warning" : row.average_percentage >= 70 ? "success" : "info"}>
                            {row.average_percentage}% average
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>
            </div>

            <div className="space-y-6">
              <Card>
                <CardHeader title="Learners to check in with" description="Flagged by the mastery rules, not by a diagnosis." />
                <CardBody>
                  {!interventions.data || interventions.data.length === 0 ? (
                    <p className="text-sm text-muted">No open recommendations right now.</p>
                  ) : (
                    <ul className="space-y-2">
                      {interventions.data.slice(0, 5).map((item) => (
                        <li key={item.id} className="rounded-lg border border-line p-3">
                          <p className="text-sm font-medium text-ink">{item.student_name ?? "Learner"}</p>
                          <p className="text-xs text-muted">{item.topic}</p>
                          <p className="mt-1 text-xs">{item.rationale}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>

              <Card>
                <CardHeader title="Quick actions" />
                <CardBody className="space-y-2">
                  <ButtonLink href="/teacher/studio" variant="secondary" size="sm" className="w-full justify-start">
                    <Sparkles className="h-4 w-4" aria-hidden /> Generate a lesson
                  </ButtonLink>
                  <ButtonLink href="/teacher/translations" variant="secondary" size="sm" className="w-full justify-start">
                    <Languages className="h-4 w-4" aria-hidden /> Review translations
                  </ButtonLink>
                  <ButtonLink href="/teacher/classes" variant="secondary" size="sm" className="w-full justify-start">
                    <GraduationCap className="h-4 w-4" aria-hidden /> Manage classes
                  </ButtonLink>
                  <ButtonLink href="/teacher/attendance" variant="secondary" size="sm" className="w-full justify-start">
                    <CalendarCheck className="h-4 w-4" aria-hidden /> Take attendance
                  </ButtonLink>
                  <ButtonLink href="/teacher/assessments" variant="secondary" size="sm" className="w-full justify-start">
                    <ClipboardCheck className="h-4 w-4" aria-hidden /> Review assessments
                  </ButtonLink>
                  <ButtonLink href="/teacher/students" variant="secondary" size="sm" className="w-full justify-start">
                    <Users className="h-4 w-4" aria-hidden /> View learners
                  </ButtonLink>
                </CardBody>
              </Card>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
