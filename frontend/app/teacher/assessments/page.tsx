"use client";

import { ClipboardCheck, Eye, Send, ShieldCheck } from "lucide-react";
import * as React from "react";

import { AssessmentBuilder } from "@/components/assessment-builder";
import { Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { Assessment } from "@/lib/types";
import { useResource } from "@/lib/useResource";

const tone = (status: string) => status === "published" || status === "approved" ? "success" : status === "in_review" ? "warning" : status === "changes_requested" ? "danger" : "neutral";

export default function TeacherAssessmentsPage() {
  const toast = useToast();
  const [selectedId, setSelectedId] = React.useState("");
  const [notes, setNotes] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const list = useResource<Assessment[]>(() => api("/assessments?limit=200"));
  React.useEffect(() => {
    if (!selectedId && list.data?.length) setSelectedId(list.data[0].id);
  }, [selectedId, list.data]);
  const detail = useResource<Assessment | null>(
    () => selectedId ? api(`/assessments/${selectedId}`) : Promise.resolve(null),
    [selectedId],
  );

  async function transition(path: string, body?: unknown, success = "Assessment updated") {
    if (!detail.data) return;
    setBusy(true);
    try {
      await api(`/assessments/${detail.data.id}/${path}`, { method: "POST", body });
      await Promise.all([list.reload(), detail.reload()]);
      toast.success(success);
      setNotes("");
    } catch (err) {
      toast.error("Could not update assessment", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  const selected = detail.data;
  return (
    <>
      <PageHeader
        title="Assessment review"
        description="Check answer keys and rubrics before publishing. Only published assessments are available to learners."
        actions={<Badge tone="info"><ShieldCheck className="mr-1 h-4 w-4" aria-hidden /> Teacher review required</Badge>}
      />
      <div className="grid gap-5 xl:grid-cols-[19rem_minmax(0,1fr)]">
        <Card className="h-fit">
          <CardHeader title="Assessments" description={`${list.data?.length ?? 0} in this school`} />
          <CardBody>
            {list.loading ? <LoadingBlock label="Loading assessments" /> : null}
            {list.error ? <ErrorState message={list.error} onRetry={list.reload} /> : null}
            {!list.loading && !list.data?.length ? <EmptyState title="No assessments yet" description="Generate one from a lesson, then review it here." /> : null}
            <ul className="space-y-2">
              {(list.data ?? []).map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(item.id)}
                    aria-pressed={selectedId === item.id}
                    className={`w-full rounded-lg border p-3 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-700 ${selectedId === item.id ? "border-brand-500 bg-brand-50" : "border-line hover:bg-slate-50"}`}
                  >
                    <span className="block text-sm font-medium">{item.title}</span>
                    <span className="mt-1 flex items-center justify-between gap-2 text-xs text-muted">
                      <span>{item.topic}</span><Badge tone={tone(item.status)}>{item.status.replaceAll("_", " ")}</Badge>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>

        <div className="space-y-4">
          {detail.loading ? <Card><LoadingBlock label="Loading review copy" /></Card> : null}
          {detail.error ? <ErrorState message={detail.error} onRetry={detail.reload} /> : null}
          {selected ? (
            <>
              <Card>
                <CardHeader
                  title={selected.title}
                  description={`${selected.subject} · ${selected.topic} · ${selected.items?.length ?? 0} questions · evidence weight ${selected.quality_weight ?? 1}`}
                  action={<Badge tone={tone(selected.status)}>{selected.status.replaceAll("_", " ")}</Badge>}
                />
                <CardBody className="space-y-3">
                  {selected.review_notes ? <p className="rounded-lg bg-amber-50 p-3 text-sm" role="status">Review note: {selected.review_notes}</p> : null}
                  {(selected.items ?? []).map((item, index) => (
                    <article key={item.id} className="rounded-lg border border-line p-3">
                      <h2 className="text-sm font-semibold">{index + 1}. {item.prompt}<span className="ml-2 font-normal text-muted">({item.points} pt{item.points === 1 ? "" : "s"})</span></h2>
                      {item.options.length ? <p className="mt-1 text-sm text-muted">Options: {item.options.join(" · ")}</p> : null}
                      <p className="mt-2 text-sm"><strong>Accepted answer:</strong> {String(item.correct_answer?.value ?? item.correct_answer?.keywords?.toString() ?? item.accepted_answers?.join("; ") ?? "—")}</p>
                      {item.rubric?.length ? (
                        <ul className="mt-2 space-y-1 text-sm">
                          {item.rubric.map((criterion, i) => <li key={i}>{criterion.points} pt — {criterion.description} <span className="text-muted">({criterion.keywords.join(", ")})</span></li>)}
                        </ul>
                      ) : null}
                      <p className="mt-1 text-xs text-muted">Partial credit: {item.partial_credit_policy ?? "proportional"}</p>
                    </article>
                  ))}
                </CardBody>
              </Card>

              {(selected.status === "draft" || selected.status === "changes_requested") ? (
                <Card>
                  <CardHeader title="Prepare review" description="Edit a returned draft if needed, then submit it for review." />
                  <CardBody className="flex flex-wrap gap-2">
                    <AssessmentBuilder
                      key={`${selected.id}-${selected.status}`}
                      lessonId={selected.lesson_id ?? ""}
                      subject={selected.subject}
                      topic={selected.topic}
                      language={selected.language_code}
                      assessment={selected}
                      onCreated={() => { list.reload(); detail.reload(); }}
                    />
                    <Button type="button" onClick={() => void transition("submit-review", undefined, "Submitted for teacher review")} loading={busy}>
                      <Send className="h-4 w-4" aria-hidden /> Submit for review
                    </Button>
                  </CardBody>
                </Card>
              ) : null}

              {selected.status === "in_review" ? (
                <Card>
                  <CardHeader title="Review decision" description="Approve for publishing, or return with a clear correction note." />
                  <CardBody className="space-y-3">
                    <label htmlFor="assessment-review-notes" className="block text-sm font-medium">Review note (required when requesting changes)</label>
                    <Textarea id="assessment-review-notes" rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Explain what needs changing, if anything." />
                    <div className="flex flex-wrap gap-2">
                      <Button type="button" onClick={() => void transition("review", { decision: "approved", notes: notes || null }, "Assessment approved")} loading={busy}>
                        <Eye className="h-4 w-4" aria-hidden /> Approve
                      </Button>
                      <Button type="button" variant="secondary" disabled={!notes.trim() || busy} onClick={() => void transition("review", { decision: "changes_requested", notes }, "Changes requested")}>
                        Request changes
                      </Button>
                    </div>
                  </CardBody>
                </Card>
              ) : null}

              {selected.status === "approved" ? (
                <Card>
                  <CardHeader title="Ready to publish" description="Learners will see it on the published lesson after this step." />
                  <CardBody><Button type="button" onClick={() => void transition("publish", undefined, "Assessment published")} loading={busy}>Publish assessment</Button></CardBody>
                </Card>
              ) : null}
            </>
          ) : null}
        </div>
      </div>
    </>
  );
}
