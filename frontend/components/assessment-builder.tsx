"use client";

import { Plus, Trash2 } from "lucide-react";
import * as React from "react";

import { Button, Dialog, DialogContent, Field, Input, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";

interface ItemDraft {
  prompt: string;
  item_type: "multiple_choice" | "short_answer" | "true_false";
  options: string;
  correct: string;
  keywords: string;
  explanation: string;
}

const EMPTY: ItemDraft = {
  prompt: "",
  item_type: "multiple_choice",
  options: "",
  correct: "",
  keywords: "",
  explanation: "",
};

export function AssessmentBuilder({
  lessonId,
  subject,
  topic,
  language,
  onCreated,
}: {
  lessonId: string;
  subject: string;
  topic: string;
  language: string;
  onCreated: () => void;
}) {
  const toast = useToast();
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [title, setTitle] = React.useState(`${topic} — check your understanding`);
  const [minutes, setMinutes] = React.useState(20);
  const [items, setItems] = React.useState<ItemDraft[]>([{ ...EMPTY }]);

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
          correct_answer:
            item.item_type === "short_answer"
              ? { keywords: item.keywords.split(",").map((k) => k.trim()).filter(Boolean) }
              : { value: item.correct.trim() },
          explanation: item.explanation.trim() || null,
          topic_tag: topic,
        }));

      if (payloadItems.length === 0) {
        toast.error("Add at least one question");
        return;
      }

      await api("/assessments", {
        method: "POST",
        body: {
          lesson_id: lessonId,
          title,
          topic,
          subject,
          language_code: language,
          difficulty: "standard",
          duration_minutes: minutes,
          items: payloadItems,
        },
      });
      toast.success("Assessment created", "Learners see it on the lesson page.");
      setOpen(false);
      setItems([{ ...EMPTY }]);
      onCreated();
    } catch (err) {
      toast.error("Could not create the assessment", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button size="sm" onClick={() => setOpen(true)}>
        <Plus className="h-4 w-4" aria-hidden /> New assessment
      </Button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent
          title="Create an assessment"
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
                      <Input
                        aria-label={`Keywords for question ${index + 1}`}
                        placeholder="Keywords that must appear, comma separated"
                        value={item.keywords}
                        onChange={(event) => update(index, { keywords: event.target.value })}
                      />
                    ) : null}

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
                Create assessment
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
