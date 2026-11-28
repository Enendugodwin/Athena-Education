"use client";

import { ArrowLeft, Languages } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import * as React from "react";

import { LessonReader } from "@/components/lesson-reader";
import { ButtonLink, Card, LoadingBlock, PageHeader, Select } from "@/components/ui";
import { api } from "@/lib/api";
import { useAccessibility } from "@/lib/a11y";
import { downloadBundle, getSavedLesson } from "@/lib/offline";
import { useToast } from "@/lib/toast";
import type { LessonContent, LanguageSummary } from "@/lib/types";
import { useOnline, useResource } from "@/lib/useResource";

function LessonPageInner() {
  const params = useParams<{ id: string }>();
  const search = useSearchParams();
  const lessonId = params.id;
  const { profile, save } = useAccessibility();
  const toast = useToast();
  const online = useOnline();
  const [language, setLanguage] = React.useState<string | null>(search.get("language"));
  const [saving, setSaving] = React.useState(false);
  const [offlineCopy, setOfflineCopy] = React.useState<LessonContent | null>(null);
  const [sessionId, setSessionId] = React.useState<string | null>(null);

  const effectiveLanguage = language ?? profile.language_code;

  const { data: languages } = useResource<{ languages: LanguageSummary[] }>(
    () => api("/languages"),
    [],
  );

  const { data, loading, error, reload } = useResource<LessonContent>(
    async () => {
      try {
        return await api<LessonContent>(
          `/lessons/${lessonId}/content?language=${encodeURIComponent(effectiveLanguage)}`,
        );
      } catch (err) {
        const saved = await getSavedLesson(lessonId);
        if (saved) {
          setOfflineCopy(saved.bundle.lesson);
          return saved.bundle.lesson;
        }
        throw err;
      }
    },
    [lessonId, effectiveLanguage],
  );

  const content = data ?? offlineCopy;

  React.useEffect(() => {
    if (!content) return;
    let cancelled = false;
    api<{ id: string }>("/learning-sessions", {
      method: "POST",
      body: {
        lesson_id: content.lesson_id,
        lesson_version_id: content.version_id,
        language_code: content.language,
        mode: profile.aac_enabled ? "aac" : profile.captions_enabled ? "captions" : "reading",
        accessibility_snapshot: {
          font_scale: profile.font_scale,
          high_contrast: profile.high_contrast,
          captions: profile.captions_enabled,
          aac: profile.aac_enabled,
          screen_reader: profile.screen_reader_optimized,
        },
        offline: !online,
      },
    })
      .then((session) => {
        if (!cancelled) setSessionId(session.id);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [content?.lesson_id]);

  React.useEffect(() => {
    if (!sessionId) return;
    const timer = window.setInterval(() => {
      api(`/learning-sessions/${sessionId}`, {
        method: "PATCH",
        body: { seconds_active: 60, blocks_viewed: [], events: [] },
      }).catch(() => undefined);
    }, 60000);
    return () => window.clearInterval(timer);
  }, [sessionId]);

  async function saveForOffline() {
    setSaving(true);
    try {
      const bundle = await downloadBundle(lessonId, effectiveLanguage);
      setOfflineCopy(bundle.lesson);
      toast.success("Saved on this device", "You can open this lesson without a connection.");
    } catch (err) {
      toast.error("Could not save the lesson", err instanceof Error ? err.message : undefined);
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHeader
        breadcrumb={
          <Link href="/student/lessons" className="inline-flex items-center gap-1 underline">
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> My lessons
          </Link>
        }
        title={content?.title ?? "Lesson"}
        description={content ? `${content.subject} · ${content.grade_level}` : undefined}
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <label htmlFor="lesson-language" className="mb-1 block text-xs font-medium text-muted">
                <Languages className="mr-1 inline h-3.5 w-3.5" aria-hidden />
                Lesson language
              </label>
              <Select
                id="lesson-language"
                value={effectiveLanguage}
                onChange={async (event) => {
                  const next = event.target.value;
                  setLanguage(next);
                  await save({ language_code: next });
                }}
                className="min-w-44"
              >
                {(languages?.languages ?? []).map((language) => (
                  <option key={language.code} value={language.code}>
                    {language.name} ({language.native_name})
                  </option>
                ))}
                {!languages ? <option value={effectiveLanguage}>{effectiveLanguage}</option> : null}
              </Select>
            </div>
            <ButtonLink href="/student/accessibility" variant="secondary" size="md">
              Reading settings
            </ButtonLink>
          </div>
        }
      />

      {loading && !content ? (
        <Card>
          <LoadingBlock label="Opening the lesson" />
        </Card>
      ) : null}

      {error && !content ? (
        <Card>
          <div role="alert" className="px-5 py-6 text-sm text-danger-600">
            <p className="font-semibold">This lesson is not available</p>
            <p className="mt-1">{error}</p>
            {!online ? <p className="mt-1">You are offline and this lesson was not downloaded.</p> : null}
          </div>
        </Card>
      ) : null}

      {content ? (
        <LessonReader content={content} onSaveOffline={saveForOffline} saving={saving} />
      ) : null}
    </>
  );
}

export default function StudentLessonPage() {
  return (
    <React.Suspense
      fallback={
        <Card>
          <LoadingBlock label="Preparing the lesson" />
        </Card>
      }
    >
      <LessonPageInner />
    </React.Suspense>
  );
}
