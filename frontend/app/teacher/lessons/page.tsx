"use client";

import { BookOpen, Filter, Plus } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, ButtonLink, Card, CardBody, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { LessonSummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, statusTone } from "@/lib/utils";

export default function TeacherLessonsPage() {
  const [status, setStatus] = React.useState("");
  const [search, setSearch] = React.useState("");
  const [query, setQuery] = React.useState("");

  const { data, loading, error, reload } = useResource<LessonSummary[]>(() => {
    const params = new URLSearchParams();
    if (status) params.set("status", status);
    if (query) params.set("search", query);
    const suffix = params.toString();
    return api(`/lessons${suffix ? `?${suffix}` : ""}`);
  }, [status, query]);

  return (
    <>
      <PageHeader
        title="Lessons"
        description="Every lesson you created or that is published in your school."
        actions={<ButtonLink href="/teacher/studio"><Plus className="h-4 w-4" aria-hidden /> New lesson</ButtonLink>}
      />

      <Card className="mb-5">
        <CardBody className="flex flex-wrap items-end gap-3">
          <div className="min-w-56 flex-1">
            <label htmlFor="lesson-search" className="mb-1 block text-sm font-medium">
              Search
            </label>
            <Input
              id="lesson-search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") setQuery(search);
              }}
              placeholder="Title or topic"
            />
          </div>
          <div className="w-44">
            <label htmlFor="status-filter" className="mb-1 block text-sm font-medium">
              <Filter className="mr-1 inline h-3.5 w-3.5" aria-hidden />
              Status
            </label>
            <Select id="status-filter" value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="">All</option>
              <option value="draft">Draft</option>
              <option value="approved">Approved</option>
              <option value="published">Published</option>
              <option value="archived">Archived</option>
            </Select>
          </div>
        </CardBody>
      </Card>

      {loading ? <Card><LoadingBlock label="Loading lessons" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data && data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<BookOpen className="h-8 w-8" aria-hidden />}
              title="No lessons match"
              description="Try a different filter, or create a new lesson in the studio."
              action={<ButtonLink href="/teacher/studio">Open lesson studio</ButtonLink>}
            />
          </CardBody>
        </Card>
      ) : null}

      {data && data.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Lesson</Th>
                <Th>Subject / grade</Th>
                <Th>Status</Th>
                <Th>Languages</Th>
                <Th>Updated</Th>
                <Th><span className="sr-only">Actions</span></Th>
              </tr>
            </thead>
            <tbody>
              {data.map((lesson) => (
                <tr key={lesson.id}>
                  <Td>
                    <Link href={`/teacher/lessons/${lesson.id}`} className="font-medium text-ink hover:underline">
                      {lesson.title}
                    </Link>
                    <p className="text-xs text-muted">v{lesson.version ?? "—"} · {lesson.origin.replace("_", " ")}</p>
                  </Td>
                  <Td>
                    <p>{lesson.subject}</p>
                    <p className="text-xs text-muted">{lesson.grade_level}</p>
                  </Td>
                  <Td><Badge tone={statusTone(lesson.status)}>{lesson.status.replace("_", " ")}</Badge></Td>
                  <Td>
                    <p>{lesson.source_language.toUpperCase()} + {lesson.translation_count}</p>
                  </Td>
                  <Td className="whitespace-nowrap text-xs text-muted">{dateLabel(lesson.updated_at)}</Td>
                  <Td>
                    <Link href={`/teacher/lessons/${lesson.id}`} className="text-sm font-medium text-brand-700 underline">
                      Open
                    </Link>
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}
    </>
  );
}
