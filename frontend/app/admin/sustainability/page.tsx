"use client";

import { Leaf, PackageCheck, Recycle, Truck } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Card, CardBody, CardHeader, ErrorState, LoadingBlock, PageHeader, Progress, Stat, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { SustainabilitySummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, percent } from "@/lib/utils";

interface SustainabilityEvent {
  id: string;
  event_type: string;
  quantity: number;
  weight_kg: number;
  co2e_kg: number;
  value_usd: number;
  verified: boolean;
  notes: string | null;
  created_at: string;
}

export default function SustainabilityPage() {
  const summary = useResource<SustainabilitySummary>(() => api("/sustainability/summary"));
  const events = useResource<SustainabilityEvent[]>(() => api("/sustainability/events"));

  return (
    <>
      <PageHeader
        title="Sustainability"
        description="Verified impact is calculated only from completed transfers. Projected impact is shown separately and is never counted as achieved."
      />

      {summary.loading ? <Card><LoadingBlock label="Calculating impact" /></Card> : null}
      {summary.error ? <ErrorState message={summary.error} onRetry={summary.reload} /> : null}

      {summary.data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Units reused" value={summary.data.verified.units_reused} hint="Verified transactions only" />
            <Stat label="CO₂e avoided" value={`${summary.data.verified.co2e_kg_avoided} kg`} hint="Verified" />
            <Stat label="Shortages addressed" value={summary.data.verified.transfers_completed} hint="Completed transfers" />
            <Stat
              label="Stock utilisation"
              value={
                summary.data.inventory.utilisation_rate === null
                  ? "—"
                  : percent(summary.data.inventory.utilisation_rate)
              }
              hint={`${summary.data.inventory.units_held} held vs ${summary.data.inventory.units_needed} needed`}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader
                title="Verified impact"
                description="Recorded from completed, physically verified transfers."
                action={<Badge tone="success"><PackageCheck className="h-3.5 w-3.5" aria-hidden /> verified</Badge>}
              />
              <CardBody className="space-y-3">
                <div>
                  <Progress
                    value={Math.min(100, (summary.data.inventory.utilisation_rate ?? 0) * 100)}
                    label="Stock against stated need"
                    tone={(summary.data.inventory.utilisation_rate ?? 0) < 0.8 ? "warning" : "success"}
                  />
                </div>
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Mass reused</dt>
                    <dd className="font-medium">{summary.data.verified.weight_kg} kg</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Value reused</dt>
                    <dd className="font-medium">${summary.data.verified.value_usd}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Events</dt>
                    <dd className="font-medium">{summary.data.verified.events}</dd>
                  </div>
                  <div>
                    <dt className="text-xs uppercase tracking-wide text-muted">Sent to others</dt>
                    <dd className="font-medium">{summary.data.as_supplier.units_redistributed} units</dd>
                  </div>
                </dl>
              </CardBody>
            </Card>

            <Card>
              <CardHeader
                title="Projected impact"
                description="Approved or in-transit transfers. Not yet realised."
                action={<Badge tone="warning">estimated</Badge>}
              />
              <CardBody className="space-y-3">
                <p className="flex items-center gap-2 text-2xl font-semibold">
                  <Truck className="h-5 w-5 text-warning-600" aria-hidden />
                  {summary.data.estimated.transfers_in_flight}
                  <span className="text-sm font-normal text-muted">transfers in flight</span>
                </p>
                <p className="text-sm text-muted">
                  {summary.data.estimated.co2e_kg_projected} kg CO₂e projected once these complete.
                </p>
                <p className="rounded-lg bg-warning-50 px-3 py-2 text-xs text-amber-900">
                  {summary.data.estimated.note}
                </p>
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title="Impact ledger" description="Every recorded event, with its verification state." />
            <CardBody>
              {events.loading ? <LoadingBlock label="Loading the ledger" /> : null}
              {events.data && events.data.length === 0 ? (
                <p className="text-sm text-muted">No sustainability events recorded yet.</p>
              ) : null}
              {events.data && events.data.length > 0 ? (
                <TableWrap>
                  <thead>
                    <tr>
                      <Th>Event</Th>
                      <Th>Quantity</Th>
                      <Th>Weight</Th>
                      <Th>CO₂e</Th>
                      <Th>Value</Th>
                      <Th>Verified</Th>
                      <Th>Recorded</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.data.map((event) => (
                      <tr key={event.id}>
                        <Td className="font-medium">{event.event_type.replace(/_/g, " ")}</Td>
                        <Td>{event.quantity}</Td>
                        <Td>{event.weight_kg} kg</Td>
                        <Td>{event.co2e_kg} kg</Td>
                        <Td>${event.value_usd}</Td>
                        <Td>{event.verified ? <Badge tone="success">verified</Badge> : <Badge>estimated</Badge>}</Td>
                        <Td className="text-xs text-muted">{dateLabel(event.created_at)}</Td>
                      </tr>
                    ))}
                  </tbody>
                </TableWrap>
              ) : null}
            </CardBody>
          </Card>

          <Alert tone="info" title="How these numbers are produced">
            Weight and CO₂e use each resource&apos;s catalogue values multiplied by the quantity that
            physically moved. Nothing is extrapolated or assumed: if it is not in the ledger, it is not
            counted.
          </Alert>
        </div>
      ) : null}
    </>
  );
}
