"use client";

import { ArrowLeft, CheckCircle2, CloudOff, Timer, Volume2, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import * as React from "react";

import { Badge, Button, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, Select } from "@/components/ui";
import { VoiceInputButton } from "@/components/voice-input-button";
import { api } from "@/lib/api";
import { useAccessibility, useReadAloud } from "@/lib/a11y";
import { queueSubmission } from "@/lib/offline";
import { useToast } from "@/lib/toast";
import type { Assessment, MasteryRecord, Recommendation, Submission } from "@/lib/types";
import { useOnline, useResource } from "@/lib/useResource";
import { percent } from "@/lib/utils";

const AAC_WORDS = [
  "because",
  "light",
  "water",
  "glucose",
  "oxygen",
  "plants",
  "energy",
  "carbon dioxide",
  "it happens",
  "I am not sure",
];

function AssessmentInner() {
  const params = useParams<{ id: string }>();
  const search = useSearchParams();
  const assessmentId = params.id;
  const { profile } = useAccessibility();
  const toast = useToast();
  const online = useOnline();
  const { speak } = useReadAloud();
  const [answers, setAnswers] = React.useState<Record<string, string>>({});
  const [voiceUsed, setVoiceUsed] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [result, setResult] = React.useState<{
    submission: Submission;
    mastery: MasteryRecord[];
    recommendations: Recommendation[];
    offline?: boolean;
  } | null>(null);
  const [language, setLanguage] = React.useState<string | null>(search.get("language"));
  const [secondsLeft, setSecondsLeft] = React.useState<number | null>(null);

  const { data: assessment, loading, error, reload } = useResource<Assessment>(
    () => api<Assessment>(`/assessments/${assessmentId}`),
    [assessmentId],
  );

  React.useEffect(() => {
    if (!assessment) return;
    const multiplier = profile.extended_time ? 2 : 1;
    setSecondsLeft(assessment.duration_minutes * 60 * multiplier);
  }, [assessment, profile.extended_time]);

  React.useEffect(() => {
    if (secondsLeft === null) return;
    if (secondsLeft <= 0) return;
    const timer = window.setInterval(() => setSecondsLeft((value) => (value === null ? null : Math.max(0, value - 1))), 1000);
    return () => window.clearInterval(timer);
  }, [secondsLeft]);

  const items = assessment?.items ?? [];
  const answered = Object.keys(answers).filter((key) => String(answers[key] ?? "").trim()).length;
  const progress = items.length ? (answered / items.length) * 100 : 0;

  function setAnswer(itemId: string, value: string) {
    setAnswers((current) => ({ ...current, [itemId]: value }));
  }

  async function submit() {
    if (!assessment) return;
    setBusy(true);
    const normalizedAnswers = Object.fromEntries(items.map((item) => {
      const value = answers[item.id] ?? "";
      return [item.id, item.item_type === "matching" || item.item_type === "ordering"
        ? value.split(/[,;\n]/).map((part) => part.trim()).filter(Boolean)
        : value];
    })) as Record<string, string | string[]>;
    const payload = {
      answers: normalizedAnswers,
      language_code: language ?? profile.language_code,
      input_mode: voiceUsed ? "voice" : profile.aac_enabled ? "aac" : "keyboard",
      accessibility_snapshot: {
        assessment_id: assessment.id,
        font_scale: profile.font_scale,
        captions: profile.captions_enabled,
        aac: profile.aac_enabled,
        extended_time: profile.extended_time,
      },
    };

    try {
      if (!online) throw new Error("offline");
      const response = await api<{
        submission: Submission;
        mastery: MasteryRecord[];
        recommendations: Recommendation[];
      }>(`/assessments/${assessment.id}/submissions`, { method: "POST", body: payload });
      setResult(response);
      toast.success("Assessment submitted", `Score: ${percent((response.submission.percentage ?? 0) / 100, 0)}`);
    } catch (err) {
      if (!online || (err instanceof Error && err.message === "offline")) {
        await queueSubmission({
          assessmentId: assessment.id,
          answers: payload.answers,
          languageCode: payload.language_code,
          inputMode: payload.input_mode,
        });
        toast.info(
          "Saved on this device",
          "You are offline. This has NOT reached the server yet — it will sync automatically.",
        );
        setResult(null);
      } else {
        toast.error("Could not submit", err instanceof Error ? err.message : undefined);
      }
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <Card>
        <LoadingBlock label="Loading the assessment" />
      </Card>
    );
  }

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (!assessment) return null;

  if (result) {
    const submission = result.submission;
    return (
      <>
        <PageHeader
          title="Your result"
          description={`${assessment.title} · attempt ${submission.attempt_number}`}
          actions={<ButtonLink href="/student/progress" variant="secondary">See my progress</ButtonLink>}
        />
        <div className="grid gap-6 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader
              title={`${submission.score} / ${submission.max_score} points`}
              description={`${percent((submission.percentage ?? 0) / 100, 0)} correct`}
            />
            <CardBody className="space-y-4">
              {submission.item_results.map((item, index) => (
                <div key={item.item_id} className="rounded-lg border border-line p-3">
                  <p className="flex items-start gap-2 text-sm font-medium">
                    {item.correct ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 text-success-600" aria-hidden />
                    ) : (
                      <XCircle className="mt-0.5 h-4 w-4 text-danger-600" aria-hidden />
                    )}
                    <span>
                      Question {index + 1}: {item.correct ? "correct" : "not yet correct"}
                    </span>
                  </p>
                  <p className="mt-1 text-xs text-muted">Your answer: {item.given || "—"}</p>
                  {!item.correct ? (
                    <p className="mt-1 text-sm text-slate-700">
                      <span className="font-medium">Idea to revisit:</span> {item.feedback}
                    </p>
                  ) : null}
                </div>
              ))}
            </CardBody>
          </Card>

          <div className="space-y-4">
            <Card>
              <CardHeader title="What this means" level={2} />
              <CardBody className="space-y-3">
                {result.mastery.length === 0 ? (
                  <p className="text-sm text-muted">Mastery will update on your next attempt.</p>
                ) : (
                  result.mastery.map((record) => (
                    <Progress
                      key={record.topic}
                      value={record.mastery_score * 100}
                      label={`${record.topic} — ${record.level}`}
                      tone={record.level === "foundational" ? "warning" : record.level === "advanced" ? "success" : "brand"}
                    />
                  ))
                )}
              </CardBody>
            </Card>
            {result.recommendations.length > 0 ? (
              <Card>
                <CardHeader title="Suggested next steps" level={2} />
                <CardBody>
                  <ul className="space-y-2 text-sm">
                    {result.recommendations.slice(0, 3).map((item, index) => (
                      <li key={index} className="rounded border border-line p-2">
                        <p className="font-medium">{item.message}</p>
                        <p className="text-xs text-muted">{item.reason}</p>
                      </li>
                    ))}
                  </ul>
                </CardBody>
              </Card>
            ) : null}
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader
        breadcrumb={
          <Link href="/student/lessons" className="inline-flex items-center gap-1 underline">
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Back
          </Link>
        }
        title={assessment.title}
        description={assessment.instructions ?? "Answer every question in the way that suits you best."}
        actions={
          <div className="flex items-center gap-2">
            {secondsLeft !== null ? (
              <Badge tone={secondsLeft < 60 ? "danger" : "info"}>
                <Timer className="h-3.5 w-3.5" aria-hidden />
                {Math.floor(secondsLeft / 60)}:{String(secondsLeft % 60).padStart(2, "0")}
                {profile.extended_time ? " (extended)" : ""}
              </Badge>
            ) : null}
            <Badge tone="neutral">{assessment.difficulty}</Badge>
          </div>
        }
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="space-y-4">
          <Card>
            <CardBody>
              <Progress value={progress} label={`${answered} of ${items.length} answered`} />
            </CardBody>
          </Card>

          <form
            onSubmit={(event) => {
              event.preventDefault();
              void submit();
            }}
            className="space-y-4"
          >
            {items.map((item, index) => (
              <fieldset key={item.id} className="rounded-[var(--radius-card)] border border-line bg-surface px-5 py-4">
                <legend className="px-1 text-sm font-semibold text-brand-700">
                  Question {index + 1} of {items.length}
                </legend>
                <p className="mt-1 whitespace-pre-line text-base text-ink">{item.prompt}</p>
                {item.stimulus ? <p className="mt-2 text-sm text-muted">{item.stimulus}</p> : null}

                <div className="mt-3 space-y-2">
                  {item.item_type === "multiple_choice" || item.item_type === "true_false" ? (
                    (item.options.length ? item.options : ["True", "False"]).map((option) => (
                      <label
                        key={option}
                        className="flex cursor-pointer items-start gap-2 rounded-lg border border-line px-3 py-2 text-sm hover:bg-slate-50"
                      >
                        <input
                          type="radio"
                          name={`item-${item.id}`}
                          value={option}
                          checked={answers[item.id] === option}
                          onChange={() => setAnswer(item.id, option)}
                          className="mt-1"
                        />
                        <span>{option}</span>
                      </label>
                    ))
                  ) : (
                    <textarea
                      aria-label={`Answer for question ${index + 1}`}
                      className="w-full rounded-lg border border-line px-3 py-2 text-sm"
                      rows={3}
                      value={answers[item.id] ?? ""}
                      onChange={(event) => setAnswer(item.id, event.target.value)}
                      placeholder={item.item_type === "matching" || item.item_type === "ordering"
                        ? "Enter answers in order, separated by commas."
                        : "Type your answer. You can also build it with the symbol board."}
                    />
                  )}
                </div>

                <div className="mt-3 flex flex-wrap items-start gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => speak(item.prompt + (item.options.length ? ". Options: " + item.options.join(", ") : ""), language ?? profile.language_code)}
                  >
                    <Volume2 className="h-3.5 w-3.5" aria-hidden /> Read question
                  </Button>
                  {profile.aac_enabled && item.item_type === "short_answer" ? (
                    <AacInline
                      onPick={(word) => setAnswer(item.id, `${answers[item.id] ?? ""} ${word}`.trim())}
                    />
                  ) : null}
                  {profile.voice_input_enabled && item.item_type !== "multiple_choice" && item.item_type !== "true_false" ? (
                    <VoiceInputButton
                      language={language ?? profile.language_code}
                      onTranscript={(text) => {
                        setAnswer(item.id, `${answers[item.id] ?? ""} ${text}`.trim());
                        setVoiceUsed(true);
                      }}
                    />
                  ) : null}
                </div>
              </fieldset>
            ))}

            <Card>
              <CardBody className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-muted">
                  {online
                    ? "Your answers go straight to your teacher's dashboard."
                    : "You are offline. Answers are saved on this device and synced later."}
                </p>
                <Button type="submit" loading={busy} disabled={answered === 0}>
                  {online ? "Submit assessment" : "Save on this device"}
                </Button>
              </CardBody>
            </Card>
          </form>
        </div>

        <aside className="space-y-4">
          <Card>
            <CardHeader title="Question map" level={2} />
            <CardBody>
              <ul className="grid grid-cols-5 gap-2">
                {items.map((item, index) => {
                  const done = Boolean(String(answers[item.id] ?? "").trim());
                  return (
                    <li key={item.id}>
                      <a
                        href={`#item-${item.id}`}
                        onClick={() =>
                          document
                            .querySelector(`fieldset:nth-of-type(${index + 1})`)
                            ?.scrollIntoView({ block: "center" })
                        }
                        className={`flex h-9 items-center justify-center rounded border text-xs font-medium ${
                          done ? "border-success-600 bg-success-50 text-success-600" : "border-line bg-white text-muted"
                        }`}
                        aria-label={`Question ${index + 1} ${done ? "answered" : "not answered"}`}
                      >
                        {index + 1}
                      </a>
                    </li>
                  );
                })}
              </ul>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Your accommodations" level={2} />
            <CardBody className="space-y-1 text-sm text-muted">
              <p>Extended time: {profile.extended_time ? "yes (double time)" : "no"}</p>
              <p>Symbol board: {profile.aac_enabled ? "on" : "off"}</p>
              <p>Captions: {profile.captions_enabled ? "on" : "off"}</p>
              <p>No microphone is ever required.</p>
              <Link href="/student/accessibility" className="text-brand-700 underline">
                Adjust settings
              </Link>
            </CardBody>
          </Card>

          {!online ? (
            <Card>
              <CardBody>
                <p className="flex items-center gap-2 text-sm text-warning-600">
                  <CloudOff className="h-4 w-4" aria-hidden />
                  Offline mode: nothing is sent until you reconnect.
                </p>
              </CardBody>
            </Card>
          ) : null}
        </aside>
      </div>
    </>
  );
}

function AacInline({ onPick }: { onPick: (word: string) => void }) {
  return (
    <div className="flex flex-wrap gap-1">
      {AAC_WORDS.map((word) => (
        <button
          key={word}
          type="button"
          onClick={() => onPick(word)}
          className="rounded border border-brand-200 bg-brand-50 px-2 py-1 text-xs font-medium text-brand-900"
        >
          {word}
        </button>
      ))}
    </div>
  );
}

export default function AssessmentPage() {
  return (
    <React.Suspense
      fallback={
        <Card>
          <LoadingBlock label="Preparing the assessment" />
        </Card>
      }
    >
      <AssessmentInner />
    </React.Suspense>
  );
}
