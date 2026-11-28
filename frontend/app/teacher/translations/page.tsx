"use client";

import { CheckCircle2, Languages, XCircle } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { Translation } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { percent, statusTone } from "@/lib/utils";

type QueueItem = Translation & { lesson_title: string | null; subject: string | null };

export default function TranslationQueuePage() {
  const toast = useToast();
  const { data, loading, error, reload } = useResource<QueueItem[]>(() =>
    api("/translations/review-queue"),
  );

  async function decide(item: QueueItem, decision: "approved" | "rejected" | "changes_requested") {
    try {
      await api(`/translations/${item.id}/review`, {
        method: "POST",
        body: { decision, notes: "Reviewed in the translation queue", checklist: {} },
      });
      toast.success(`Marked ${decision.replace("_", " ")}`);
      reload();
    } catch (err) {
      toast.error("Could not update the translation", err instanceof Error ? err.message : undefined);
    }
  }

  return (
    <>
      <PageHeader
        title="Translation review"
        description="Every translation starts as a draft. Learners only ever see a version a teacher approved."
      />

      <div className="mb-5">
        <Alert tone="info" title="Quality gates run automatically">
          ATHENA checks completeness, preserved numbers, formulas and glossary terms before a
          translation reaches this queue. Those checks raise issues — they do not approve anything.
        </Alert>
      </div>

      {loading ? <Card><LoadingBlock label="Loading the review queue" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data && data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<Languages className="h-8 w-8" aria-hidden />}
              title="Nothing waiting for review"
              description="New translations and corrections appear here as soon as they are generated."
            />
          </CardBody>
        </Card>
      ) : null}

      <ul className="space-y-4">
        {(data ?? []).map((item) => (
          <li key={item.id}>
            <Card>
              <CardHeader
                title={`${item.lesson_title ?? "Lesson"} → ${item.language_code.toUpperCase()}`}
                description={`${item.subject ?? ""} · ${item.provider ?? "unknown provider"} · revision ${item.revision}`}
                action={<Badge tone={statusTone(item.status)}>{item.status.replace("_", " ")}</Badge>}
              />
              <CardBody className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Completeness</p>
                    <p className="text-sm font-medium">{percent(item.completeness)}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Quality score</p>
                    <p className="text-sm font-medium">{percent(item.quality_score)}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Glossary terms</p>
                    <p className="text-sm font-medium">{item.glossary_applied}</p>
                  </div>
                </div>

                {item.degraded ? (
                  <p className="rounded border border-amber-200 bg-warning-50 px-3 py-2 text-xs text-amber-900">
                    Offline demo engine output: glossary substitution only. Do not approve unless you
                    have replaced the text with a real translation.
                  </p>
                ) : null}

                <details className="rounded border border-line p-3">
                  <summary className="cursor-pointer text-sm font-medium">Inspect the translation</summary>
                  <div className="mt-2 space-y-2">
                    <p className="text-sm font-semibold">{item.title}</p>
                    {item.summary ? <p className="text-sm text-muted">{item.summary}</p> : null}
                    {item.blocks.slice(0, 6).map((block, index) => (
                      <div key={index} className="rounded bg-slate-50 p-2 text-xs">
                        {block.heading ? <p className="font-semibold">{block.heading}</p> : null}
                        <p className="whitespace-pre-line">{block.body}</p>
                      </div>
                    ))}
                  </div>
                </details>

                <div className="flex flex-wrap gap-2">
                  <Button size="sm" onClick={() => void decide(item, "approved")}>
                    <CheckCircle2 className="h-4 w-4" aria-hidden /> Approve for learners
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => void decide(item, "changes_requested")}>
                    Request corrections
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => void decide(item, "rejected")}>
                    <XCircle className="h-4 w-4" aria-hidden /> Reject
                  </Button>
                  <Link
                    href={`/teacher/lessons/${item.lesson_id}`}
                    className="inline-flex h-8 items-center px-2 text-sm font-medium text-brand-700 underline"
                  >
                    Open the lesson
                  </Link>
                </div>
              </CardBody>
            </Card>
          </li>
        ))}
      </ul>
    </>
  );
}
