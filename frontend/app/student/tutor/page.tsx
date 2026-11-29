"use client";

import { Send, Sparkles, Volume2 } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, PageHeader, Select } from "@/components/ui";
import { VoiceInputButton } from "@/components/voice-input-button";
import { api } from "@/lib/api";
import { useAccessibility, useReadAloud } from "@/lib/a11y";
import { useToast } from "@/lib/toast";
import type { LanguageSummary, LessonSummary, TutorAnswer } from "@/lib/types";
import { useResource } from "@/lib/useResource";

interface ChatTurn {
  role: "learner" | "athena";
  text: string;
  answer?: TutorAnswer;
}

export default function TutorPage() {
  const { profile } = useAccessibility();
  const { speak } = useReadAloud();
  const toast = useToast();
  const [question, setQuestion] = React.useState("");
  const [lessonId, setLessonId] = React.useState("");
  const [language, setLanguage] = React.useState(profile.language_code || "en");
  const [busy, setBusy] = React.useState(false);
  const [turns, setTurns] = React.useState<ChatTurn[]>([]);
  const endRef = React.useRef<HTMLDivElement | null>(null);

  const { data: lessons } = useResource<LessonSummary[]>(() => api("/lessons"));
  const { data: languages } = useResource<{ languages: LanguageSummary[] }>(() => api("/languages"));

  React.useEffect(() => {
    setLanguage(profile.language_code || "en");
  }, [profile.language_code]);

  React.useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest", behavior: profile.reduced_motion ? "auto" : "smooth" });
  }, [turns, profile.reduced_motion]);

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setTurns((current) => [...current, { role: "learner", text }]);
    setQuestion("");
    setBusy(true);
    try {
      const answer = await api<TutorAnswer>("/tutor/ask", {
        method: "POST",
        body: {
          question: text,
          lesson_id: lessonId || null,
          language,
          reading_level: profile.simplified_language ? "simple" : "standard",
        },
      });
      setTurns((current) => [...current, { role: "athena", text: answer.answer, answer }]);
    } catch (err) {
      toast.error("The tutor could not answer", err instanceof Error ? err.message : undefined);
      setTurns((current) => [
        ...current,
        {
          role: "athena",
          text: "I could not reach the tutor just now. Please try again in a moment.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Ask ATHENA"
        description="Answers come only from your approved lessons. If something is not covered, the tutor says so instead of inventing an answer."
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_19rem]">
        <Card className="flex min-h-[32rem] flex-col">
          <CardHeader
            title="Conversation"
            action={<Badge tone="brand"><Sparkles className="h-3.5 w-3.5" aria-hidden />Grounded in lessons</Badge>}
          />
          <CardBody className="flex-1 space-y-4" >
            {turns.length === 0 ? (
              <EmptyState
                icon={<Sparkles className="h-7 w-7" aria-hidden />}
                title="Ask about a lesson you are studying"
                description="For example: “Why do plants release oxygen?” or “Explain fractions with an example I can picture.”"
              />
            ) : (
              <ol className="space-y-4">
                {turns.map((turn, index) => (
                  <li key={index}>
                    <div
                      className={
                        turn.role === "learner"
                          ? "ml-auto max-w-[46rem] rounded-lg bg-brand-600 px-4 py-3 text-sm text-white"
                          : "max-w-[46rem] rounded-lg border border-line bg-slate-50 px-4 py-3 text-sm text-ink"
                      }
                    >
                      <p className="text-xs font-semibold uppercase tracking-wide opacity-80">
                        {turn.role === "learner" ? "You" : "ATHENA"}
                      </p>
                      <p className="mt-1 whitespace-pre-line">{turn.text}</p>

                      {turn.answer ? (
                        <div className="mt-3 space-y-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge tone={turn.answer.confidence === "low" ? "warning" : "success"}>
                              confidence: {turn.answer.confidence}
                            </Badge>
                            {turn.answer.degraded ? (
                              <Badge tone="warning">offline content engine</Badge>
                            ) : null}
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => speak(turn.answer?.answer ?? "", language)}
                            >
                              <Volume2 className="h-3.5 w-3.5" aria-hidden /> Read aloud
                            </Button>
                          </div>
                          {turn.answer.follow_up ? (
                            <p className="text-xs text-muted">{turn.answer.follow_up}</p>
                          ) : null}
                          {turn.answer.citations.length > 0 ? (
                            <details className="rounded border border-line bg-white p-2">
                              <summary className="cursor-pointer text-xs font-medium text-brand-700">
                                Where this comes from ({turn.answer.citations.length})
                              </summary>
                              <ul className="mt-2 space-y-2">
                                {turn.answer.citations.map((citation) => (
                                  <li key={`${citation.lesson_id}-${citation.block_key}`} className="text-xs">
                                    <p className="font-medium text-ink">{citation.lesson_title}</p>
                                    <p className="text-muted">{citation.excerpt}</p>
                                  </li>
                                ))}
                              </ul>
                            </details>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ol>
            )}
            <div ref={endRef} />
          </CardBody>

          <form onSubmit={ask} className="border-t border-line px-5 py-4">
            <label htmlFor="tutor-question" className="mb-1 block text-sm font-medium text-ink">
              Your question
            </label>
            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <textarea
                id="tutor-question"
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                rows={2}
                maxLength={1000}
                className="min-h-11 flex-1 rounded-lg border border-line px-3 py-2 text-sm"
                placeholder="Type your question. No microphone is needed."
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void ask(event as unknown as React.FormEvent);
                  }
                }}
              />
              {profile.voice_input_enabled ? (
                <VoiceInputButton
                  language={language}
                  onTranscript={(text) => setQuestion((current) => `${current} ${text}`.trim())}
                />
              ) : null}
              <Button type="submit" loading={busy} disabled={!question.trim()}>
                <Send className="h-4 w-4" aria-hidden /> Ask
              </Button>
            </div>
          </form>
        </Card>

        <aside className="space-y-4">
          <Card>
            <CardHeader title="Focus on a lesson" level={2} />
            <CardBody className="space-y-3">
              <label htmlFor="tutor-lesson" className="block text-sm font-medium text-ink">
                Lesson (optional)
              </label>
              <Select id="tutor-lesson" value={lessonId} onChange={(event) => setLessonId(event.target.value)}>
                <option value="">All my lessons</option>
                {(lessons ?? []).map((lesson) => (
                  <option key={lesson.id} value={lesson.id}>
                    {lesson.title}
                  </option>
                ))}
              </Select>

              <label htmlFor="tutor-language" className="block text-sm font-medium text-ink">
                Answer language
              </label>
              <Select id="tutor-language" value={language} onChange={(event) => setLanguage(event.target.value)}>
                {(languages?.languages ?? []).map((item) => (
                  <option key={item.code} value={item.code}>
                    {item.name} ({item.native_name})
                  </option>
                ))}
              </Select>
            </CardBody>
          </Card>

          <Alert tone="info" title="How the tutor works">
            It searches your assigned lessons, then answers only from the passages it found. It
            cannot see other learners, other schools or your personal details.
          </Alert>

          {profile.aac_enabled ? (
            <Card>
              <CardHeader title="Quick phrases" level={2} />
              <CardBody>
                <div className="flex flex-wrap gap-2">
                  {["Please explain more slowly", "Can you give an example?", "I do not understand"].map(
                    (phrase) => (
                      <button
                        key={phrase}
                        type="button"
                        onClick={() => setQuestion(phrase)}
                        className="rounded border border-brand-200 bg-brand-50 px-2 py-1 text-xs font-medium text-brand-900"
                      >
                        {phrase}
                      </button>
                    ),
                  )}
                </div>
              </CardBody>
            </Card>
          ) : null}
        </aside>
      </div>
    </>
  );
}
