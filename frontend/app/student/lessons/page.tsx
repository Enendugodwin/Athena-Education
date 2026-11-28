"use client";

import { BookOpen, CircleCheck, Languages, WifiOff } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import type { LessonSummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel } from "@/lib/utils";

export default function StudentLessonsPage() {
  const { data, loading, error, reload } = useResource<LessonSummary[]>(() => api("/lessons"));

  return (
    <>
      <PageHeader
        title="My lessons"
        description="Everything your teacher has published and shared with you."
        actions={
          <ButtonLink href="/student/offline" variant="secondary" size="sm">
            <WifiOff className="h-4 w-4" aria-hidden />
            Offline lessons
          </ButtonLink>
        }
      />

      {loading ? (
        <Card>
          <LoadingBlock label="Loading your lessons" />
        </Card>
      ) : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data && data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<BookOpen className="h-8 w-8" aria-hidden />}
              title="No lessons yet"
              description="Your teacher has not published a lesson to your class yet. Check again later."
            />
          </CardBody>
        </Card>
      ) : null}

      {data && data.length > 0 ? (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {data.map((lesson) => (
            <li key={lesson.id}>
              <Card className="flex h-full flex-col">
                <CardHeader
                  title={lesson.title}
                  description={`${lesson.subject} · ${lesson.grade_level}`}
                  level={2}
                  action={
                    <Badge tone={lesson.status === "published" ? "success" : "neutral"}>
                      <CircleCheck className="h-3.5 w-3.5" aria-hidden />
                      {lesson.status}
                    </Badge>
                  }
                />
                <CardBody className="flex flex-1 flex-col justify-between gap-4">
                  <div className="space-y-1 text-sm text-muted">
                    <p className="flex items-center gap-1.5">
                      <Languages className="h-3.5 w-3.5" aria-hidden />
                      Original language: {lesson.source_language.toUpperCase()}
                    </p>
                    {lesson.translation_count > 0 ? (
                      <p>{lesson.translation_count} translated version(s) available</p>
                    ) : null}
                    <p>Updated {dateLabel(lesson.updated_at)}</p>
                  </div>
                  <ButtonLink href={`/student/lessons/${lesson.id}`} variant="primary" size="sm">
                    Open lesson
                  </ButtonLink>
                </CardBody>
              </Card>
            </li>
          ))}
        </ul>
      ) : null}

      <p className="mt-6 text-xs text-muted">
        Need a different language or larger text?{" "}
        <Link href="/student/accessibility" className="underline">
          Open accessibility settings
        </Link>
        .
      </p>
    </>
  );
}
