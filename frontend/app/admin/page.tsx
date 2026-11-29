"use client";

import { AlertTriangle, BookOpen, Boxes, GraduationCap, Recycle, Users } from "lucide-react";
import * as React from "react";

import { EvidenceCharts } from "@/components/evidence-charts";
import { Alert, Badge, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, Stat } from "@/components/ui";
import { api } from "@/lib/api";
import type { InventoryLine, SustainabilitySummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";


interface Overview {
  counts: { teachers: number; students: number; classes: number; published_lessons: number; draft_lessons: number };
  translations: number;
  submissions: number;
  inventory: { lines_below_need: number; pending_transfers: number };
}

export default function AdminOverviewPage() {
  const overview = useResource<Overview>(() => api("/schools/overview"));
  const sustainability = useResource<SustainabilitySummary>(() => api("/sustainability/summary"));
  const shortages = useResource<Array<{ shortfall: number }>>(() => api("/inventory/shortages"));

  return (
    <>
      <PageHeader
        title="School overview"
        description="Teaching, learning and resource position for your school."
        actions={
          <>
            <ButtonLink href="/admin/inventory" variant="secondary">Inventory</ButtonLink>
            <ButtonLink href="/admin/transfers">Redistribution</ButtonLink>
          </>
        }
      />

      {overview.loading ? <Card><LoadingBlock label="Loading the school overview" /></Card> : null}
      {overview.error ? <ErrorState message={overview.error} onRetry={overview.reload} /> : null}

      {overview.data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Teachers" value={overview.data.counts.teachers} hint="Active staff accounts" />
            <Stat label="Learners" value={overview.data.counts.students} />
            <Stat label="Published lessons" value={overview.data.counts.published_lessons} hint={`${overview.data.counts.draft_lessons} in draft`} />
            <Stat label="Classes" value={overview.data.counts.classes} />
          </div>

          <EvidenceCharts />

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader title="Teaching activity" description="Real counts from the platform." />
              <CardBody className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-3">
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Lesson versions translated</p>
                    <p className="mt-1 text-xl font-semibold">{overview.data.translations}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Assessments submitted</p>
                    <p className="mt-1 text-xl font-semibold">{overview.data.submissions}</p>
                  </div>
                  <div>
                    <p className="text-xs uppercase tracking-wide text-muted">Pending transfers</p>
                    <p className="mt-1 text-xl font-semibold">{overview.data.inventory.pending_transfers}</p>
                  </div>
                </div>

                {overview.data.counts.published_lessons === 0 ? (
                  <Alert tone="info" title="No published lessons yet">
                    Ask a teacher to generate a lesson in the studio, review it, then publish it.
                  </Alert>
                ) : null}
              </CardBody>
            </Card>

            <Card>
              <CardHeader title="Resource position" />
              <CardBody className="space-y-3">
                {sustainability.data ? (
                  <>
                    <div>
                      <Progress
                        value={Math.min(100, (sustainability.data.inventory.utilisation_rate ?? 0) * 100)}
                        label="Stock against stated need"
                        tone={
                          (sustainability.data.inventory.utilisation_rate ?? 0) < 0.8 ? "warning" : "success"
                        }
                      />
                    </div>
                    <p className="text-sm text-muted">
                      {sustainability.data.inventory.shortage_lines} line(s) below need ·{" "}
                      {sustainability.data.inventory.units_held} units held
                    </p>
                    <div className="rounded-lg bg-success-50 px-3 py-2 text-sm text-green-900">
                      <p className="font-medium">
                        {sustainability.data.verified.units_reused} units reused
                      </p>
                      <p className="text-xs">
                        {sustainability.data.verified.co2e_kg_avoided} kg COâ‚‚e avoided (verified
                        transactions only)
                      </p>
                    </div>
                  </>
                ) : (
                  <p className="text-sm text-muted">Loading…</p>
                )}
                <ButtonLink href="/admin/sustainability" variant="secondary" size="sm">
                  <Recycle className="h-4 w-4" aria-hidden /> Sustainability report
                </ButtonLink>
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader
              title="Shortages to resolve"
              description="Derived from inventory counts and stated need."
              action={<ButtonLink href="/admin/transfers" variant="secondary" size="sm"><AlertTriangle className="h-4 w-4" aria-hidden /> Find surplus</ButtonLink>}
            />
            <CardBody>
              {!shortages.data || shortages.data.length === 0 ? (
                <EmptyState icon={<Boxes className="h-8 w-8" aria-hidden />} title="No shortages recorded" description="Update your inventory to get matching recommendations." />
              ) : (
                <ul className="divide-y divide-line">
                  {shortages.data.slice(0, 6).map((line, index) => (
                    <li key={index} className="flex items-center justify-between py-2 text-sm">
                      <span>Short by {line.shortfall} units</span>
                      <Badge tone="warning">shortage</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          <div className="grid gap-4 sm:grid-cols-3">
            <ButtonLink href="/admin/people" variant="secondary" className="justify-start">
              <Users className="h-4 w-4" aria-hidden /> Manage teachers
            </ButtonLink>
            <ButtonLink href="/admin/classes" variant="secondary" className="justify-start">
              <GraduationCap className="h-4 w-4" aria-hidden /> Classes
            </ButtonLink>
            <ButtonLink href="/admin/inventory" variant="secondary" className="justify-start">
              <BookOpen className="h-4 w-4" aria-hidden /> Textbooks and equipment
            </ButtonLink>
          </div>
        </div>
      ) : null}
    </>
  );
}

