"use client";

import { Plus, Trash2 } from "lucide-react";
import * as React from "react";

import { Button, Dialog, DialogContent, Field, Input, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { Assessment } from "@/lib/types";

interface ItemDraft {
  prompt: string;
  item_type: "multiple_choice" | "short_answer" | "true_false" | "matching" | "ordering";
  options: string;
  correct: string;
  keywords: string;
  acceptedAnswers: string;
  points: string;
  rubric: string;
  partialCreditPolicy: "proportional" | "all_or_nothing";
  explanation: string;
}

const EMPTY: ItemDraft = {
  prompt: "",
  item_type: "multiple_choice",
  options: "",
  correct: "",
  keywords: "",
  acceptedAnswers: "",
  points: "1",
  rubric: "",
  partialCreditPolicy: "proportional",
  explanation: "",
};

export function AssessmentBuilder({
  lessonId,
  subject,
  topic,
  language,
  onCreated,
  assessment,
}: {
  lessonId: string;
  subject: string;
  topic: string;
  language: string;
  onCreated: () => void;
  assessment?: Assessment;
}) {
  const toast = useToast();
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [title, setTitle] = React.useState(assessment?.title ?? `${topic} — check your understanding`);
  const [minutes, setMinutes] = React.useState(assessment?.duration_minutes ?? 20);
  const [qualityWeight, setQualityWeight] = React.useState(assessment?.quality_weight ?? 1);
  const [items, setItems] = React.useState<ItemDraft[]>(assessment?.items?.map((item) => {
    const correct = item.correct_answer ?? {};
    return {
      prompt: item.prompt,
      item_type: item.item_type as ItemDraft["item_type"],
      options: item.options.join(", "),
      correct: item.item_type === "matching"
        ? JSON.stringify(correct.pairs ?? [])
        : item.item_type === "ordering"
          ? (Array.isArray(correct.sequence) ? correct.sequence.join(", ") : "")
          : String(correct.value ?? ""),
      keywords: Array.isArray(correct.keywords) ? correct.keywords.join(", ") : "",
      acceptedAnswers: (item.accepted_answers ?? []).join(" | "),
      points: String(item.points),
      rubric: (item.rubric ?? []).map((row) => `${row.description} | ${row.points} | ${row.keywords.join(", ")}`).join("\n"),
      partialCreditPolicy: item.partial_credit_policy ?? "proportional",
      explanation: item.explanation ?? "",
    };
  }) ?? [{ ...EMPTY }]);

  function update(index: number, patch: Partial<ItemDraft>) {
    setItems((current) => current.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      const payloadItems = items
        .filter((item) => item.prompt.trim())
        .map((item) => ({
          item_type: item.item_type,
          prompt: item.prompt.trim(),
          options:
            item.item_type === "multiple_choice"
              ? item.options.split(",").map((option) => option.trim()).filter(Boolean)
              : [],
          correct_answer: item.item_type === "short_answer"
            ? { keywords: item.keywords.split(",").map((k) => k.trim()).filter(Boolean) }
            : item.item_type === "matching"
              ? JSON.parse(item.correct || "[]")
              : item.item_type === "ordering"
                ? { sequence: item.correct.split(",").map((part) => part.trim()).filter(Boolean) }
                : { value: item.correct.trim() },
          accepted_answers: item.acceptedAnswers.split("|").map((answer) => answer.trim()).filter(Boolean),
          points: Number(item.points) || 1,
          partial_credit_policy: item.partialCreditPolicy,
          rubric: item.rubric.trim()
            ? item.rubric.split("\n").filter((line) => line.trim()).map((line) => {
                const [description = "", points = "", keywords = ""] = line.split("|");
                return {
                  description: description.trim(),
                  points: Number(points.trim()),
                  keywords: keywords.split(",").map((word) => word.trim()).filter(Boolean),
                };
              })
            : [],
          explanation: item.explanation.trim() || null,
          topic_tag: topic,
        }));

      if (payloadItems.length === 0) {
        toast.error("Add at least one question");
        return;
      }

      const payload = {
          lesson_id: lessonId,
          title,
          topic,
          subject,
          language_code: language,
          difficulty: "standard",
          duration_minutes: minutes,
          quality_weight: qualityWeight,
          items: payloadItems,
      };
      await api(assessment ? `/assessments/${assessment.id}` : "/assessments", {
        method: assessment ? "PATCH" : "POST",
        body: assessment
          ? { title: payload.title, instructions: assessment.instructions, quality_weight: qualityWeight, items: payloadItems }
          : payload,
      });
      toast.success(assessment ? "Draft updated" : "Assessment saved as a draft", "Submit it for review, approve it, then publish it for learners.");
      setOpen(false);
      if (!assessment) setItems([{ ...EMPTY }]);
      onCreated();
    } catch (err) {
      toast.error("Could not create the assessment", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button size="sm" variant={assessment ? "secondary" : "primary"} onClick={() => setOpen(true)}>
        <Plus className="h-4 w-4" aria-hidden /> {assessment ? "Edit returned draft" : "New assessment"}
      </Button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          title={assessment ? "Edit assessment draft" : "Create an assessment"}
          description="Answer keys are stored with the assessment and never sent to learners."
          wide
        >
          <form onSubmit={submit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <Field label="Title" htmlFor="a-title" required>
                  <Input id="a-title" value={title} onChange={(event) => setTitle(event.target.value)} required />
                </Field>
              </div>
              <Field label="Minutes" htmlFor="a-minutes">
                <Input
                  id="a-minutes"
                  type="number"
                  min={1}
                  max={180}
                  value={minutes}
                  onChange={(event) => setMinutes(Number(event.target.value))}
                />
              </Field>
            </div>
            <div className="max-w-sm">
              <Field label="Assessment evidence quality (0–1)" htmlFor="a-quality">
                <Input id="a-quality" type="number" min={0} max={1} step={0.1} value={qualityWeight} onChange={(event) => setQualityWeight(Number(event.target.value))} />
              </Field>
              <p className="mt-1 text-xs text-muted">Lower values reduce this assessment’s influence on mastery estimates.</p>
            </div>

            <div className="space-y-4">
              {items.map((item, index) => (
                <fieldset key={index} className="rounded-lg border border-line p-3">
                  <legend className="px-1 text-sm font-semibold text-brand-700">
                    Question {index + 1}
                  </legend>

                  <div className="space-y-2">
                    <Textarea
                      aria-label={`Prompt for question ${index + 1}`}
                      rows={2}
                      placeholder="Question text"
                      value={item.prompt}
                      onChange={(event) => update(index, { prompt: event.target.value })}
                    />

                    <Select
                      aria-label={`Type for question ${index + 1}`}
                      value={item.item_type}
                      onChange={(event) =>
                        update(index, { item_type: event.target.value as ItemDraft["item_type"] })
                      }
                    >
                      <option value="multiple_choice">Multiple choice</option>
                      <option value="true_false">True / false</option>
                      <option value="short_answer">Short answer</option>
                      <option value="matching">Matching</option>
                      <option value="ordering">Ordering</option>
                    </Select>

                    {item.item_type === "multiple_choice" ? (
                      <>
                        <Input
                          aria-label={`Options for question ${index + 1}`}
                          placeholder="Options, comma separated"
                          value={item.options}
                          onChange={(event) => update(index, { options: event.target.value })}
                        />
                        <Input
                          aria-label={`Correct option for question ${index + 1}`}
                          placeholder="Correct option (exact text)"
                          value={item.correct}
                          onChange={(event) => update(index, { correct: event.target.value })}
                        />
                      </>
                    ) : null}

                    {item.item_type === "true_false" ? (
                      <Select
                        aria-label={`Correct answer for question ${index + 1}`}
                        value={item.correct || "True"}
                        onChange={(event) => update(index, { correct: event.target.value })}
                      >
                        <option value="True">True</option>
                        <option value="False">False</option>
                      </Select>
                    ) : null}

                    {item.item_type === "short_answer" ? (
                      <div className="space-y-2">
                        <Input
                          aria-label={`Keywords for question ${index + 1}`}
                          placeholder="Keywords, comma separated (partial credit)"
                          value={item.keywords}
                          onChange={(event) => update(index, { keywords: event.target.value })}
                        />
                        <Input
                          aria-label={`Accepted answers for question ${index + 1}`}
                          placeholder="Accepted full answers, separated with |"
                          value={item.acceptedAnswers}
                          onChange={(event) => update(index, { acceptedAnswers: event.target.value })}
                        />
                        <Textarea
                          aria-label={`Rubric criteria for question ${index + 1}`}
                          rows={3}
                          placeholder={"Rubric, one per line: criterion | points | keywords\nExample: Names the process | 1 | photosynthesis, glucose"}
                          value={item.rubric}
                          onChange={(event) => update(index, { rubric: event.target.value })}
                        />
                      </div>
                    ) : null}

                    {item.item_type === "matching" || item.item_type === "ordering" ? (
                      <Textarea
                        aria-label={`Answer key for question ${index + 1}`}
                        rows={2}
                        value={item.correct}
                        placeholder={item.item_type === "matching" ? 'Pairs as JSON, e.g. [["sun","star"],["moon","satellite"]]' : "Correct order, comma separated"}
                        onChange={(event) => update(index, { correct: event.target.value })}
                      />
                    ) : null}

                    <div className="grid gap-2 sm:grid-cols-2">
                      <Input
                        aria-label={`Points for question ${index + 1}`}
                        type="number"
                        min={0}
                        max={100}
                        step={0.25}
                        value={item.points}
                        onChange={(event) => update(index, { points: event.target.value })}
                      />
                      <Select
                        aria-label={`Partial credit policy for question ${index + 1}`}
                        value={item.partialCreditPolicy}
                        onChange={(event) => update(index, { partialCreditPolicy: event.target.value as ItemDraft["partialCreditPolicy"] })}
                      >
                        <option value="proportional">Award proportional partial credit</option>
                        <option value="all_or_nothing">All or nothing</option>
                      </Select>
                    </div>

                    <Input
                      aria-label={`Feedback for question ${index + 1}`}
                      placeholder="Feedback shown after answering"
                      value={item.explanation}
                      onChange={(event) => update(index, { explanation: event.target.value })}
                    />
                  </div>

                  {items.length > 1 ? (
                    <div className="mt-2 text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setItems(items.filter((_, i) => i !== index))}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden /> Remove
                      </Button>
                    </div>
                  ) : null}
                </fieldset>
              ))}
            </div>

            <Button type="button" variant="secondary" size="sm" onClick={() => setItems([...items, { ...EMPTY }])}>
              <Plus className="h-4 w-4" aria-hidden /> Add question
            </Button>

            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                {assessment ? "Save draft" : "Create draft"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
