"use client";

import {
  ArrowLeft,
  CheckCircle2,
  ClipboardCheck,
  FileText,
  Languages,
  Plus,
  Send,
  Trash2,
  Users,
  Volume2,
} from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import * as React from "react";

import { AssessmentBuilder } from "@/components/assessment-builder";
import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader, Select, Textarea } from "@/components/ui";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/controls";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { Block, ClassRoom, LanguageSummary, LessonDetail, StudentRecord, Translation } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateTimeLabel, percent, statusTone } from "@/lib/utils";

const BLOCK_TYPES = [
  "introduction",
  "objectives",
  "explanation",
  "example",
  "diagram",
  "activity",
  "exercise",
  "summary",
  "resources",
  "note",
];

export default function TeacherLessonPage() {
  const params = useParams<{ id: string }>();
  const lessonId = params.id;
  const toast = useToast();
  const { data, loading, error, reload } = useResource<LessonDetail>(() => api(`/lessons/${lessonId}`), [lessonId]);
  const { data: languages } = useResource<{ languages: LanguageSummary[] }>(() => api("/languages"));
  const { data: classes } = useResource<ClassRoom[]>(() => api("/classes"));
  const { data: students } = useResource<StudentRecord[]>(() => api("/students"));

  const [blocks, setBlocks] = React.useState<Block[]>([]);
  const [editing, setEditing] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [translateCodes, setTranslateCodes] = React.useState<string[]>([]);
  const [assignClass, setAssignClass] = React.useState("");
  const [assignStudent, setAssignStudent] = React.useState("");
  const [jobId, setJobId] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (data?.current_version?.blocks) {
      setBlocks(data.current_version.blocks.map((block) => ({ ...block })));
    }
  }, [data?.current_version?.id]);

  React.useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const job = await api<{ status: string; error_message?: string | null }>(`/ai/jobs/${jobId}`);
        if (cancelled) return;
        if (job.status === "succeeded") {
          window.clearInterval(timer);
          toast.success("Background job finished");
          setJobId(null);
          reload();
        } else if (job.status === "failed") {
          window.clearInterval(timer);
          toast.error("Background job failed", job.error_message ?? undefined);
          setJobId(null);
        }
      } catch {
        /* ignore */
      }
    }, 1500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  async function approve() {
    try {
      await api(`/lessons/${lessonId}/approve`, { method: "POST" });
      toast.success("Version approved");
      reload();
    } catch (err) {
      toast.error("Could not approve", err instanceof Error ? err.message : undefined);
    }
  }

  async function publish() {
    try {
      await api(`/lessons/${lessonId}/publish`, { method: "POST" });
      toast.success("Lesson published", "Assign it to a class so learners can see it.");
      reload();
    } catch (err) {
      toast.error("Could not publish", err instanceof Error ? err.message : undefined);
    }
  }

  async function saveVersion() {
    setSaving(true);
    try {
      await api(`/lessons/${lessonId}/versions`, {
        method: "POST",
        body: {
          title: data?.title,
          summary: data?.current_version?.summary,
          objectives: data?.current_version?.objectives ?? [],
          duration_minutes: data?.current_version?.duration_minutes ?? 40,
          difficulty: data?.current_version?.difficulty ?? "standard",
          blocks: blocks.map((block) => ({
            block_type: block.block_type,
            heading: block.heading,
            body: block.body,
            structured: block.structured ?? {},
            accessibility: block.accessibility ?? {},
          })),
          change_note: "Teacher edit in the lesson studio",
        },
      });
      toast.success("Saved as a new version", "Approve it when you are ready to publish.");
      setEditing(false);
      reload();
    } catch (err) {
      toast.error("Could not save", err instanceof Error ? err.message : undefined);
    } finally {
      setSaving(false);
    }
  }

  async function requestTranslation() {
    if (translateCodes.length === 0) return;
    try {
      const response = await api<{ job_id: string }>(`/lessons/${lessonId}/translations`, {
        method: "POST",
        body: { languages: translateCodes, force: false },
      });
      setJobId(response.job_id);
      toast.info("Translation started", "You will review the result before learners see it.");
      setTranslateCodes([]);
    } catch (err) {
      toast.error("Could not start translation", err instanceof Error ? err.message : undefined);
    }
  }

  async function review(translation: Translation, decision: "approved" | "changes_requested" | "rejected") {
    try {
      await api(`/translations/${translation.id}/review`, {
        method: "POST",
        body: { decision, notes: "Reviewed in the translation studio", checklist: { terminology: true } },
      });
      toast.success(`Translation ${decision.replace("_", " ")}`);
      reload();
    } catch (err) {
      toast.error("Review failed", err instanceof Error ? err.message : undefined);
    }
  }

  async function generateCaptions() {
    try {
      const response = await api<{ job_id: string }>(`/lessons/${lessonId}/captions`, {
        method: "POST",
        body: { language: data?.source_language ?? "en" },
      });
      setJobId(response.job_id);
    } catch (err) {
      toast.error("Could not generate captions", err instanceof Error ? err.message : undefined);
    }
  }

  async function generateAudio() {
    try {
      const response = await api<{ job_id: string }>(`/lessons/${lessonId}/audio`, {
        method: "POST",
        body: { language: data?.source_language ?? "en" },
      });
      setJobId(response.job_id);
      toast.info("Audio request queued", "A provider must be configured for server-side speech.");
    } catch (err) {
      toast.error("Could not request audio", err instanceof Error ? err.message : undefined);
    }
  }

  async function assign() {
    if (!assignClass && !assignStudent) return;
    try {
      await api(`/lessons/${lessonId}/assign`, {
        method: "POST",
        body: {
          class_id: assignClass || null,
          student_id: assignStudent || null,
        },
      });
      toast.success("Lesson assigned");
      setAssignClass("");
      setAssignStudent("");
    } catch (err) {
      toast.error("Could not assign", err instanceof Error ? err.message : undefined);
    }
  }

  if (loading) return <Card><LoadingBlock label="Loading the lesson" /></Card>;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!data) return null;

  const version = data.current_version;
  const canPublish = version?.status === "approved" || data.status === "published";

  return (
    <>
      <PageHeader
        breadcrumb={
          <Link href="/teacher/lessons" className="inline-flex items-center gap-1 underline">
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Lessons
          </Link>
        }
        title={data.title}
        description={`${data.subject} · ${data.grade_level} · version ${version?.version ?? "—"} · ${data.origin.replace("_", " ")}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={statusTone(data.status)}>{data.status.replace("_", " ")}</Badge>
            <Button variant="secondary" size="sm" onClick={approve} disabled={version?.status === "published"}>
              <CheckCircle2 className="h-4 w-4" aria-hidden /> Approve
            </Button>
            <Button size="sm" onClick={publish} disabled={!canPublish}>
              <Send className="h-4 w-4" aria-hidden /> Publish
            </Button>
          </div>
        }
      />

      {data.generation_meta?.degraded ? (
        <div className="mb-5">
          <Alert tone="warning" title="Generated by the offline content engine">
            No language model was configured, so this lesson is curated demonstration content or a
            template scaffold. Review every block before publishing.
          </Alert>
        </div>
      ) : null}

      <Tabs defaultValue="content">
        <TabsList>
          <TabsTrigger value="content">Content</TabsTrigger>
          <TabsTrigger value="translations">Translations ({data.translations.length})</TabsTrigger>
          <TabsTrigger value="accessibility">Accessibility assets</TabsTrigger>
          <TabsTrigger value="assessment">Assessment ({data.assessments.length})</TabsTrigger>
          <TabsTrigger value="assign">Assign</TabsTrigger>
        </TabsList>

        <TabsContent value="content">
          <Card>
            <CardHeader
              title="Canonical content"
              description="One source of truth. Edits create a new immutable version."
              action={
                editing ? (
                  <div className="flex gap-2">
                    <Button variant="secondary" size="sm" onClick={() => setEditing(false)}>
                      Cancel
                    </Button>
                    <Button size="sm" onClick={saveVersion} loading={saving}>
                      Save version
                    </Button>
                  </div>
                ) : (
                  <Button variant="secondary" size="sm" onClick={() => setEditing(true)}>
                    <FileText className="h-4 w-4" aria-hidden /> Edit
                  </Button>
                )
              }
            />
            <CardBody className="space-y-4">
              {version?.summary ? <p className="text-sm text-muted">{version.summary}</p> : null}
              {version?.objectives?.length ? (
                <div>
                  <h3 className="text-sm font-semibold text-ink">Objectives</h3>
                  <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
                    {version.objectives.map((objective, index) => (
                      <li key={index}>{objective}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="space-y-3">
                {(editing ? blocks : version?.blocks ?? []).map((block, index) => (
                  <div key={block.block_key ?? index} className="rounded-lg border border-line p-3">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <Badge tone="neutral">{block.block_type}</Badge>
                      {editing ? (
                        <div className="flex gap-2">
                          <Select
                            aria-label={`Block type for block ${index + 1}`}
                            value={block.block_type}
                            onChange={(event) => {
                              const next = [...blocks];
                              next[index] = { ...block, block_type: event.target.value };
                              setBlocks(next);
                            }}
                            className="h-8 w-40"
                          >
                            {BLOCK_TYPES.map((type) => (
                              <option key={type} value={type}>
                                {type}
                              </option>
                            ))}
                          </Select>
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={`Remove block ${index + 1}`}
                            onClick={() => setBlocks(blocks.filter((_, i) => i !== index))}
                          >
                            <Trash2 className="h-4 w-4" aria-hidden />
                          </Button>
                        </div>
                      ) : null}
                    </div>
                    {editing ? (
                      <div className="space-y-2">
                        <Input
                          aria-label={`Heading for block ${index + 1}`}
                          value={block.heading ?? ""}
                          onChange={(event) => {
                            const next = [...blocks];
                            next[index] = { ...block, heading: event.target.value };
                            setBlocks(next);
                          }}
                          placeholder="Heading"
                        />
                        <Textarea
                          aria-label={`Body for block ${index + 1}`}
                          rows={4}
                          value={block.body}
                          onChange={(event) => {
                            const next = [...blocks];
                            next[index] = { ...block, body: event.target.value };
                            setBlocks(next);
                          }}
                        />
                        {block.block_type === "diagram" ? (
                          <Input
                            aria-label={`Alt text for diagram ${index + 1}`}
                            value={(block.accessibility?.alt_text as string) ?? ""}
                            onChange={(event) => {
                              const next = [...blocks];
                              next[index] = {
                                ...block,
                                accessibility: { ...(block.accessibility ?? {}), alt_text: event.target.value },
                              };
                              setBlocks(next);
                            }}
                            placeholder="Describe the diagram in words (required for accessibility)"
                          />
                        ) : null}
                      </div>
                    ) : (
                      <>
                        {block.heading ? <p className="font-medium">{block.heading}</p> : null}
                        <p className="whitespace-pre-line text-sm text-slate-700">{block.body}</p>
                        {block.block_type === "diagram" ? (
                          <p className="mt-2 rounded bg-brand-50 p-2 text-xs text-brand-900">
                            Alt text: {(block.accessibility?.alt_text as string) ?? "missing"}
                          </p>
                        ) : null}
                      </>
                    )}
                  </div>
                ))}
              </div>

              {editing ? (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() =>
                    setBlocks([
                      ...blocks,
                      {
                        block_key: `new_${Date.now()}`,
                        ordinal: blocks.length + 1,
                        block_type: "explanation",
                        heading: "",
                        body: "",
                      },
                    ])
                  }
                >
                  <Plus className="h-4 w-4" aria-hidden /> Add block
                </Button>
              ) : null}
            </CardBody>
          </Card>
        </TabsContent>

        <TabsContent value="translations">
          <Card>
            <CardHeader
              title="Translations"
              description="Machine translation is a draft. A teacher approves every language before learners see it."
            />
            <CardBody className="space-y-4">
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-64">
                  <label htmlFor="translate-language" className="mb-1 block text-sm font-medium">
                    Add languages
                  </label>
                  <Select
                    id="translate-language"
                    value=""
                    onChange={(event) => {
                      const code = event.target.value;
                      if (code && !translateCodes.includes(code)) {
                        setTranslateCodes([...translateCodes, code]);
                      }
                    }}
                  >
                    <option value="">Choose a language…</option>
                    {(languages?.languages ?? [])
                      .filter((language) => language.code !== data.source_language)
                      .map((language) => (
                        <option key={language.code} value={language.code}>
                          {language.name} ({language.native_name}) · {language.support_level}
                        </option>
                      ))}
                  </Select>
                </div>
                <Button onClick={requestTranslation} disabled={translateCodes.length === 0}>
                  <Languages className="h-4 w-4" aria-hidden /> Translate
                </Button>
              </div>

              {translateCodes.length > 0 ? (
                <div className="flex flex-wrap gap-2">
                  {translateCodes.map((code) => (
                    <Badge key={code} tone="brand">
                      {code}
                    </Badge>
                  ))}
                </div>
              ) : null}

              {data.translations.length === 0 ? (
                <EmptyState
                  icon={<Languages className="h-8 w-8" aria-hidden />}
                  title="No translations yet"
                  description="Choose one or more languages above. Translations run as a background job."
                />
              ) : (
                <ul className="space-y-3">
                  {data.translations.map((translation) => (
                    <li key={translation.id} className="rounded-lg border border-line p-4">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-semibold text-ink">
                            {translation.language_code.toUpperCase()} · {translation.title}
                          </p>
                          <p className="mt-1 text-xs text-muted">
                            Provider {translation.provider ?? "—"} · completeness{" "}
                            {percent(translation.completeness)} · quality {percent(translation.quality_score)} ·
                            {translation.glossary_applied} glossary term(s)
                          </p>
                          {translation.quality_report?.counts ? (
                            <p className="mt-1 text-xs text-muted">
                              Issues:{" "}
                              {Object.entries(translation.quality_report.counts)
                                .filter(([, value]) => value > 0)
                                .map(([key, value]) => `${key} ${value}`)
                                .join(", ") || "none"}
                            </p>
                          ) : null}
                          {translation.degraded ? (
                            <p className="mt-1 text-xs text-warning-600">
                              Produced by the offline demo engine — glossary substitution only, not a
                              fluent translation.
                            </p>
                          ) : null}
                        </div>
                        <Badge tone={statusTone(translation.status)}>{translation.status.replace("_", " ")}</Badge>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-2">
                        <Button size="sm" onClick={() => void review(translation, "approved")}>
                          <CheckCircle2 className="h-4 w-4" aria-hidden /> Approve
                        </Button>
                        <Button variant="secondary" size="sm" onClick={() => void review(translation, "changes_requested")}>
                          Request changes
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => void review(translation, "rejected")}>
                          Reject
                        </Button>
                      </div>
                      <details className="mt-3">
                        <summary className="cursor-pointer text-xs font-medium text-brand-700">
                          Preview translated blocks
                        </summary>
                        <div className="mt-2 space-y-2">
                          {translation.blocks.map((block, index) => (
                            <div key={index} className="rounded bg-slate-50 p-2 text-xs">
                              {block.heading ? <p className="font-semibold">{block.heading}</p> : null}
                              <p className="whitespace-pre-line">{block.body}</p>
                            </div>
                          ))}
                        </div>
                      </details>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </TabsContent>

        <TabsContent value="accessibility">
          <Card>
            <CardHeader
              title="Accessibility assets"
              description="Captions and transcripts are generated from the lesson text. Audio needs a speech provider."
              action={
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" onClick={generateCaptions}>
                    <ClipboardCheck className="h-4 w-4" aria-hidden /> Captions
                  </Button>
                  <Button variant="secondary" size="sm" onClick={generateAudio}>
                    <Volume2 className="h-4 w-4" aria-hidden /> Audio
                  </Button>
                </div>
              }
            />
            <CardBody>
              {data.assets.length === 0 ? (
                <p className="text-sm text-muted">No accessibility assets yet.</p>
              ) : (
                <ul className="divide-y divide-line">
                  {data.assets.map((asset) => (
                    <li key={asset.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                      <div>
                        <p className="text-sm font-medium text-ink">
                          {asset.kind} · {asset.language_code.toUpperCase()}
                        </p>
                        <p className="text-xs text-muted">
                          {asset.provider ?? "athena"} ·{" "}
                          {asset.mime_type ?? "unknown type"}
                          {asset.byte_size ? ` · ${Math.round(asset.byte_size / 1024)} KB` : ""}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {(asset.kind === "diagram" || asset.kind === "image") && asset.url ? (
                          <img
                            src={asset.url}
                            alt={asset.alt_text ?? "Lesson image"}
                            className="h-16 w-24 rounded border border-line bg-white object-contain"
                            loading="lazy"
                          />
                        ) : null}
                        {asset.verified ? <Badge tone="success">verified</Badge> : <Badge>unverified</Badge>}
                        {asset.url ? (
                          <a href={asset.url} className="text-sm font-medium text-brand-700 underline" target="_blank" rel="noreferrer">
                            Open
                          </a>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              <div className="mt-4 rounded-lg border border-dashed border-line p-4">
                <h3 className="text-sm font-semibold text-ink">Sign language</h3>
                <p className="mt-1 text-sm text-muted">
                  ATHENA does not generate sign language. Verified Nigerian Sign Language videos can
                  be attached here once a qualified reviewer has approved them.
                </p>
              </div>
            </CardBody>
          </Card>
        </TabsContent>

        <TabsContent value="assessment">
          <Card>
            <CardHeader
              title="Assessment"
              description="Answer keys are never sent to learners."
              action={
                <AssessmentBuilder
                  lessonId={lessonId}
                  subject={data.subject}
                  topic={data.topic}
                  language={data.source_language}
                  onCreated={reload}
                />
              }
            />
            <CardBody>
              {data.assessments.length === 0 ? (
                <EmptyState title="No assessment yet" description="Generate a lesson to get a starter assessment." />
              ) : (
                <ul className="divide-y divide-line">
                  {data.assessments.map((assessment) => (
                    <li key={assessment.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                      <div>
                        <p className="text-sm font-medium text-ink">{assessment.title}</p>
                        <p className="text-xs text-muted">{assessment.difficulty}</p>
                      </div>
                      <Badge tone={statusTone(assessment.status)}>{assessment.status}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </TabsContent>

        <TabsContent value="assign">
          <Card>
            <CardHeader title="Assign to learners" description="Only published lessons can be assigned." />
            <CardBody className="space-y-4">
              {data.status !== "published" ? (
                <Alert tone="warning" title="Publish first">
                  Approve and publish this lesson before assigning it.
                </Alert>
              ) : null}
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Class" htmlFor="assign-class">
                  <Select id="assign-class" value={assignClass} onChange={(event) => setAssignClass(event.target.value)}>
                    <option value="">Choose a class…</option>
                    {(classes ?? []).map((klass) => (
                      <option key={klass.id} value={klass.id}>
                        {klass.name} ({klass.grade_level})
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Or a single learner" htmlFor="assign-student">
                  <Select id="assign-student" value={assignStudent} onChange={(event) => setAssignStudent(event.target.value)}>
                    <option value="">Choose a learner…</option>
                    {(students ?? []).map((student) => (
                      <option key={student.id} value={student.id}>
                        {student.display_name}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
              <Button onClick={assign} disabled={!assignClass && !assignStudent}>
                <Users className="h-4 w-4" aria-hidden /> Assign lesson
              </Button>
              <p className="text-xs text-muted">
                Learners see the lesson in their own language. If a translation has not been
                approved, they see the original language and are told why.
              </p>
            </CardBody>
          </Card>
        </TabsContent>
      </Tabs>

      <p className="mt-6 text-xs text-muted">Last updated {dateTimeLabel(data.updated_at)}</p>
    </>
  );
}
