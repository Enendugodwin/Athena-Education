"use client";

import { CloudOff, Download, RefreshCw, Trash2, Wifi } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Alert, Badge, Button, ButtonLink, Card, CardBody, CardHeader, EmptyState, PageHeader } from "@/components/ui";
import { downloadBundle, listPendingSubmissions, listSavedLessons, removeSavedLesson, syncPendingSubmissions } from "@/lib/offline";
import { useToast } from "@/lib/toast";
import type { LessonSummary } from "@/lib/types";
import { useOnline, useResource } from "@/lib/useResource";
import { dateTimeLabel } from "@/lib/utils";

export default function OfflinePage() {
  const online = useOnline();
  const toast = useToast();
  const [saved, setSaved] = React.useState<Array<{ lessonId: string; savedAt: string; title: string }>>([]);
  const [pending, setPending] = React.useState<Array<{ clientId: string; assessmentId: string; createdAt: string; attempts: number; lastError?: string }>>([]);
  const [syncing, setSyncing] = React.useState(false);
  const { data: lessons } = useResource<LessonSummary[]>(() => apiLessons());

  async function apiLessons() {
    const { api } = await import("@/lib/api");
    return api<LessonSummary[]>("/lessons");
  }

  const refreshLocal = React.useCallback(async () => {
    const rows = await listSavedLessons();
    setSaved(
      rows.map((row) => ({
        lessonId: row.lessonId,
        savedAt: row.savedAt,
        title: row.bundle.lesson.title,
      })),
    );
    setPending((await listPendingSubmissions()) as never);
  }, []);

  React.useEffect(() => {
    void refreshLocal();
  }, [refreshLocal]);

  async function download(lessonId: string) {
    try {
      await downloadBundle(lessonId);
      await refreshLocal();
      toast.success("Saved on this device");
    } catch (err) {
      toast.error("Download failed", err instanceof Error ? err.message : undefined);
    }
  }

  async function remove(lessonId: string) {
    await removeSavedLesson(lessonId);
    await refreshLocal();
    toast.info("Removed from this device");
  }

  async function syncNow() {
    setSyncing(true);
    try {
      const result = await syncPendingSubmissions();
      await refreshLocal();
      if (result.synced) toast.success(`${result.synced} submission(s) confirmed by the server`);
      if (result.failed) toast.error(`${result.failed} still waiting`, "They will retry automatically.");
    } finally {
      setSyncing(false);
    }
  }

  const savedIds = new Set(saved.map((item) => item.lessonId));

  return (
    <>
      <PageHeader
        title="Offline lessons"
        description="Download a lesson before you lose signal. Downloaded lessons and queued answers stay on this device until you remove them."
        actions={
          <div className="flex items-center gap-2">
            <Badge tone={online ? "success" : "warning"}>
              {online ? <Wifi className="h-3.5 w-3.5" aria-hidden /> : <CloudOff className="h-3.5 w-3.5" aria-hidden />}
              {online ? "Online" : "Offline"}
            </Badge>
            <Button variant="secondary" size="sm" onClick={syncNow} loading={syncing} disabled={!online}>
              <RefreshCw className="h-4 w-4" aria-hidden /> Sync now
            </Button>
          </div>
        }
      />

      {pending.length > 0 ? (
        <Alert
          tone="warning"
          title={`${pending.length} answer set(s) not yet on the server`}
          action={
            online ? (
              <Button size="sm" variant="secondary" onClick={syncNow} loading={syncing}>
                Sync now
              </Button>
            ) : undefined
          }
        >
          These were saved on this device. ATHENA will only say “synced” once the server confirms
          receipt.
        </Alert>
      ) : null}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Downloaded lessons" description="Available with no connection at all." />
          <CardBody>
            {saved.length === 0 ? (
              <EmptyState
                icon={<Download className="h-8 w-8" aria-hidden />}
                title="Nothing downloaded yet"
                description="Open a lesson and choose “Save for offline”."
              />
            ) : (
              <ul className="divide-y divide-line">
                {saved.map((item) => (
                  <li key={item.lessonId} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div>
                      <p className="text-sm font-medium text-ink">{item.title}</p>
                      <p className="text-xs text-muted">Saved {dateTimeLabel(item.savedAt)}</p>
                    </div>
                    <div className="flex gap-2">
                      <ButtonLink href={`/student/lessons/${item.lessonId}`} variant="secondary" size="sm">
                        Open
                      </ButtonLink>
                      <Button variant="ghost" size="sm" onClick={() => void remove(item.lessonId)}>
                        <Trash2 className="h-4 w-4" aria-hidden /> Remove
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Lessons you can download" description="Published lessons assigned to you." />
          <CardBody>
            {!lessons || lessons.length === 0 ? (
              <p className="text-sm text-muted">No lessons assigned yet.</p>
            ) : (
              <ul className="divide-y divide-line">
                {lessons.map((lesson) => (
                  <li key={lesson.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-ink">{lesson.title}</p>
                      <p className="text-xs text-muted">
                        {lesson.subject} · {lesson.grade_level}
                      </p>
                    </div>
                    {savedIds.has(lesson.id) ? (
                      <Badge tone="success">Saved</Badge>
                    ) : (
                      <Button
                        variant="primary"
                        size="sm"
                        onClick={() => void download(lesson.id)}
                        disabled={!online}
                      >
                        <Download className="h-4 w-4" aria-hidden /> Download
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader title="How syncing works" />
        <CardBody className="space-y-2 text-sm text-muted">
          <p>
            Each offline answer carries a unique id. If the connection drops mid-send, the same id
            is retried and the server recognises it — so you never submit twice or lose an answer.
          </p>
          <p>
            Conflicts are reported to you rather than silently overwritten.{" "}
            <Link href="/student/progress" className="underline">
              Check your progress
            </Link>{" "}
            after syncing.
          </p>
        </CardBody>
      </Card>
    </>
  );
}
