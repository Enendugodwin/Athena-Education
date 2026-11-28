"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { FileUp, Sparkles } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert, Badge, Button, Card, CardBody, CardHeader, Field, Input, PageHeader, Progress, Select, Spinner, Textarea } from "@/components/ui";
import { api, uploadWithProgress } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { AiJob, LanguageSummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { GRADE_LEVELS, SUBJECT_SUGGESTIONS } from "@/lib/utils";

const schema = z.object({
  subject: z.string().min(2, "Choose a subject"),
  topic: z.string().min(2, "What is the lesson about?"),
  grade_level: z.string().min(1, "Choose a grade"),
  objectives: z.string().optional(),
  duration_minutes: z.number().min(5).max(180),
  curriculum: z.string().optional(),
  difficulty: z.enum(["foundational", "standard", "advanced"]),
  language: z.string().min(2),
  auto_translate: z.array(z.string()).optional(),
});

type FormValues = z.infer<typeof schema>;

function StudioInner() {
  const router = useRouter();
  const search = useSearchParams();
  const toast = useToast();
  const [mode, setMode] = React.useState<"generate" | "upload">(
    search.get("mode") === "upload" ? "upload" : "generate",
  );
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [job, setJob] = React.useState<AiJob | null>(null);
  const [done, setDone] = React.useState(false);
  const [elapsed, setElapsed] = React.useState(0);
  const [uploading, setUploading] = React.useState(false);
  const [uploadResult, setUploadResult] = React.useState<Record<string, unknown> | null>(null);
  const [uploadPercent, setUploadPercent] = React.useState(0);
  const [selectedLanguages, setSelectedLanguages] = React.useState<string[]>(["yo", "fr"]);

  const { data: languages } = useResource<{ languages: LanguageSummary[] }>(() => api("/languages"));
  const { data: meta } = useResource<{ ai_mode: string; providers: Array<{ key: string; configured: boolean }> }>(
    () => api("/meta"),
  );

  const configuredModel = meta?.providers.some((provider) => provider.configured && provider.key !== "offline-demo");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      subject: "Science",
      grade_level: "JSS 2",
      duration_minutes: 40,
      difficulty: "standard",
      language: "en",
    },
  });

  React.useEffect(() => {
    if (!jobId) return;
    let cancelled = false;
    let timer: number;
    const poll = async () => {
      try {
        const detail = await api<AiJob>(`/ai/jobs/${jobId}`);
        if (cancelled) return;
        setJob(detail);
        if (detail.status === "succeeded") {
          const lessonId = detail.result?.lesson_id;
          toast.success("Lesson generated", "Review every block before you publish it.");
          if (typeof lessonId === "string") router.push(`/teacher/lessons/${lessonId}`);
          return;
        }
        if (detail.status === "failed") {
          toast.error("Generation failed", detail.error_message ?? undefined);
          return;
        }
      } catch {
        /* keep polling through transient errors */
      }
      timer = window.setTimeout(poll, 1500);
    };
    timer = window.setTimeout(poll, 800);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId]);

  async function onGenerate(values: FormValues) {
    setJob(null);
    try {
      const response = await api<{ job_id: string }>("/lessons/generate", {
        method: "POST",
        body: {
          ...values,
          objectives: (values.objectives ?? "")
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean),
          auto_translate: selectedLanguages,
        },
      });
      setJobId(response.job_id);
      toast.info("Generating your lesson", "This runs as a background job.");
    } catch (err) {
      toast.error("Could not start generation", err instanceof Error ? err.message : undefined);
    }
  }

  async function onUpload(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setUploading(true);
    setUploadResult(null);
    setUploadPercent(0);
    try {
      // Straight to the API: the Next proxy returns 500 on multi-megabyte
      // multipart bodies (reproduced at 18 MB).
      const result = await uploadWithProgress<Record<string, unknown>>("/uploads", form, {
        onProgress: setUploadPercent,
      });
      setUploadResult(result);
      toast.success("Material processed", "Open the draft lesson to review the extracted structure.");
      if (typeof result.job_id === "string") setJobId(result.job_id);
    } catch (err) {
      toast.error("Upload failed", err instanceof Error ? err.message : undefined);
    } finally {
      setUploading(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Lesson studio"
        description="Generate a structured lesson from a topic, or turn material you already teach into ATHENA's canonical lesson format."
      />

      {meta && !configuredModel ? (
        <div className="mb-5">
          <Alert tone="warning" title="No language model is configured">
            ATHENA is using its offline content engine: curated demonstration content plus templates.
            Everything is labelled as such and must be reviewed. Add an API key
            (<code className="rounded bg-white/60 px-1">OPENAI_API_KEY</code>, Anthropic, Gemini or
            DeepSeek) to generate real subject content.
          </Alert>
        </div>
      ) : null}

      <div className="mb-5 flex gap-2">
        <Button variant={mode === "generate" ? "primary" : "secondary"} size="sm" onClick={() => setMode("generate")}>
          <Sparkles className="h-4 w-4" aria-hidden /> Generate with AI
        </Button>
        <Button variant={mode === "upload" ? "primary" : "secondary"} size="sm" onClick={() => setMode("upload")}>
          <FileUp className="h-4 w-4" aria-hidden /> Upload material
        </Button>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {mode === "generate" ? (
            <Card>
              <CardHeader title="Generate a lesson" description="You can edit every block before publishing." />
              <CardBody>
                <form onSubmit={handleSubmit(onGenerate)} className="space-y-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Subject" htmlFor="subject" error={errors.subject?.message} required>
                      <Select id="subject" {...register("subject")}>
                        {SUBJECT_SUGGESTIONS.map((subject) => (
                          <option key={subject} value={subject}>
                            {subject}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="Grade level" htmlFor="grade_level" error={errors.grade_level?.message} required>
                      <Select id="grade_level" {...register("grade_level")}>
                        {GRADE_LEVELS.map((grade) => (
                          <option key={grade} value={grade}>
                            {grade}
                          </option>
                        ))}
                      </Select>
                    </Field>
                  </div>

                  <Field label="Topic" htmlFor="topic" error={errors.topic?.message} required>
                    <Input id="topic" placeholder="e.g. Photosynthesis" {...register("topic")} />
                  </Field>

                  <Field
                    label="Learning objectives"
                    htmlFor="objectives"
                    hint="One per line. Leave empty and ATHENA proposes objectives you can edit."
                  >
                    <Textarea
                      id="objectives"
                      rows={3}
                      placeholder={"State the word equation for photosynthesis\nExplain the role of chlorophyll"}
                      {...register("objectives")}
                    />
                  </Field>

                  <div className="grid gap-4 sm:grid-cols-3">
                    <Field label="Duration (minutes)" htmlFor="duration_minutes" error={errors.duration_minutes?.message}>
                      <Input
                        id="duration_minutes"
                        type="number"
                        min={5}
                        max={180}
                        {...register("duration_minutes", { valueAsNumber: true })}
                      />
                    </Field>
                    <Field label="Difficulty" htmlFor="difficulty">
                      <Select id="difficulty" {...register("difficulty")}>
                        <option value="foundational">Foundational</option>
                        <option value="standard">Standard</option>
                        <option value="advanced">Advanced</option>
                      </Select>
                    </Field>
                    <Field label="Language" htmlFor="language">
                      <Select id="language" {...register("language")}>
                        {(languages?.languages ?? [{ code: "en", name: "English", native_name: "English" }]).map(
                          (language) => (
                            <option key={language.code} value={language.code}>
                              {language.name}
                            </option>
                          ),
                        )}
                      </Select>
                    </Field>
                  </div>

                  <Field label="Curriculum" htmlFor="curriculum" hint="Optional, for example NERDC Basic Education.">
                    <Input id="curriculum" {...register("curriculum")} />
                  </Field>

                  <fieldset>
                    <legend className="mb-2 text-sm font-medium text-ink">
                      Translate immediately into
                    </legend>
                    <div className="flex flex-wrap gap-2">
                      {(languages?.languages ?? [])
                        .filter((language) => ["yo", "ha", "ig", "pcm", "fr", "sw", "ar"].includes(language.code))
                        .map((language) => {
                          const active = selectedLanguages.includes(language.code);
                          return (
                            <button
                              key={language.code}
                              type="button"
                              aria-pressed={active}
                              onClick={() =>
                                setSelectedLanguages((current) =>
                                  current.includes(language.code)
                                    ? current.filter((code) => code !== language.code)
                                    : [...current, language.code],
                                )
                              }
                              className={`rounded-full border px-3 py-1 text-sm ${
                                active
                                  ? "border-brand-600 bg-brand-50 text-brand-700"
                                  : "border-line bg-white text-muted"
                              }`}
                            >
                              {language.name}
                            </button>
                          );
                        })}
                    </div>
                    <p className="mt-1 text-xs text-muted">
                      Translations are created as drafts. Nothing reaches learners until a teacher
                      approves it.
                    </p>
                  </fieldset>

                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="submit" loading={isSubmitting || Boolean(jobId && !done)}>
                      <Sparkles className="h-4 w-4" aria-hidden /> Generate lesson
                    </Button>
                    {jobId ? (
                      <p className="flex items-center gap-2 text-sm text-muted" role="status" aria-live="polite">
                        <Spinner className="h-3.5 w-3.5" />
                        {job?.status === "queued"
                          ? "Queued — waiting for a worker"
                          : job?.status === "running"
                            ? "Writing the lesson"
                            : "Starting"}{" "}
                        · {elapsed}s
                      </p>
                    ) : null}
                    {job?.status === "failed" ? (
                      <Badge tone="danger">{job.error_code ?? "failed"}</Badge>
                    ) : null}
                  </div>
                  {jobId && !done ? (
                    <p className="text-xs text-muted">
                      Generation usually takes 30–60 seconds. You can keep this tab open; the lesson
                      opens automatically when it is ready. Translations then continue in the
                      background.
                    </p>
                  ) : null}
                </form>
              </CardBody>
            </Card>
          ) : (
            <Card>
              <CardHeader
                title="Upload existing material"
                description="PDF, DOCX, PPTX, TXT or an image. The file is treated as untrusted input."
              />
              <CardBody>
                <form onSubmit={onUpload} className="space-y-4">
                  <Field label="File" htmlFor="file" required>
                    <Input
                      id="file"
                      name="file"
                      type="file"
                      accept=".pdf,.docx,.pptx,.txt,.md,.png,.jpg,.jpeg,.webp"
                      required
                      className="h-auto py-2"
                    />
                  </Field>
                  <div className="grid gap-4 sm:grid-cols-3">
                    <Field label="Subject" htmlFor="upload_subject">
                      <Select id="upload_subject" name="subject" defaultValue="Science">
                        {SUBJECT_SUGGESTIONS.map((subject) => (
                          <option key={subject} value={subject}>
                            {subject}
                          </option>
                        ))}
                      </Select>
                    </Field>
                    <Field label="Topic" htmlFor="upload_topic">
                      <Input id="upload_topic" name="topic" defaultValue="Uploaded lesson" />
                    </Field>
                    <Field label="Grade level" htmlFor="upload_grade">
                      <Select id="upload_grade" name="grade_level" defaultValue="JSS 2">
                        {GRADE_LEVELS.map((grade) => (
                          <option key={grade} value={grade}>
                            {grade}
                          </option>
                        ))}
                      </Select>
                    </Field>
                  </div>
                  <Button type="submit" loading={uploading}>
                    <FileUp className="h-4 w-4" aria-hidden /> Upload and structure
                  </Button>
                </form>

                {uploadResult ? (
                  <div className="mt-5 space-y-3">
                    <Alert tone="info" title="Extraction complete">
                      {String(uploadResult.characters ?? 0)} characters read from{" "}
                      {String(uploadResult.page_count ?? 1)} page(s). Detected language:{" "}
                      {String(uploadResult.detected_language ?? "en")}.
                    </Alert>
                    {Array.isArray(uploadResult.warnings) && (uploadResult.warnings as string[]).length > 0 ? (
                      <Alert tone="warning" title="Review these warnings">
                        <ul className="list-disc pl-5">
                          {(uploadResult.warnings as string[]).map((warning) => (
                            <li key={warning}>{warning}</li>
                          ))}
                        </ul>
                      </Alert>
                    ) : null}
                    {Array.isArray(uploadResult.injection_flags) && (uploadResult.injection_flags as string[]).length > 0 ? (
                      <Alert tone="danger" title="Possible prompt-injection text detected">
                        This document contains text that looks like an instruction to an AI system.
                        It was treated as ordinary content and was not executed.
                      </Alert>
                    ) : null}
                    {typeof uploadResult.preview === "string" ? (
                      <details className="rounded border border-line p-3">
                        <summary className="cursor-pointer text-sm font-medium">Preview extracted text</summary>
                        <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap text-xs">
                          {uploadResult.preview}
                        </pre>
                      </details>
                    ) : null}
                  </div>
                ) : null}
              </CardBody>
            </Card>
          )}
        </div>

        <aside className="space-y-4">
          <Card>
            <CardHeader title="What you get" level={2} />
            <CardBody>
              <ul className="space-y-2 text-sm text-muted">
                <li>• A versioned canonical lesson with typed content blocks.</li>
                <li>• Learning objectives, examples, diagram descriptions and a summary.</li>
                <li>• An assessment draft with answer keys the learner never sees.</li>
                <li>• Accessibility metadata, including a text alternative for every diagram.</li>
              </ul>
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Review is mandatory" level={2} />
            <CardBody>
              <p className="text-sm text-muted">
                ATHENA never publishes generated content on its own. You approve the version, then
                publish it, then assign it to a class.
              </p>
            </CardBody>
          </Card>
        </aside>
      </div>
    </>
  );
}

export default function StudioPage() {
  return (
    <React.Suspense fallback={<Card><CardBody>Preparing the studio…</CardBody></Card>}>
      <StudioInner />
    </React.Suspense>
  );
}
