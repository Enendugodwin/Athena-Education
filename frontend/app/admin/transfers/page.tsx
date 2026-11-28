"use client";

import { ArrowRight, CheckCircle2, PackageCheck, Recycle, Truck } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Progress, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { RecommendationMatch, Transfer } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateLabel, percent, statusTone } from "@/lib/utils";

interface RecommendationPayload {
  requesting_school_id: string;
  distance_is_estimated: boolean;
  recommendations: RecommendationMatch[];
  note: string;
}

export default function TransfersPage() {
  const toast = useToast();
  const recommendations = useResource<RecommendationPayload>(() => api("/transfers/recommendations?limit=10"));
  const transfers = useResource<Transfer[]>(() => api("/transfers"));
  const [busyId, setBusyId] = React.useState<string | null>(null);

  async function act(id: string, action: "approve" | "verify" | "complete" | "reject") {
    setBusyId(id);
    try {
      await api(`/transfers/${id}/${action}`, {
        method: "POST",
        body: action === "reject" ? { notes: "Not available at this time" } : undefined,
      });
      toast.success(`Transfer ${action === "complete" ? "completed" : action + "d"}`);
      transfers.reload();
    } catch (err) {
      toast.error("Action failed", err instanceof Error ? err.message : undefined);
    } finally {
      setBusyId(null);
    }
  }

  async function request(match: RecommendationMatch) {
    setBusyId(match.resource_id);
    try {
      await api("/transfers", {
        method: "POST",
        body: {
          resource_id: match.resource_id,
          from_school_id: match.from_school_id,
          to_school_id: match.requesting_school_id,
          quantity: match.suggested_quantity,
          priority: match.priority,
          distance_km: match.distance_km,
          rationale: `Matched from surplus ${match.available} against a shortfall of ${match.shortfall}.`,
        },
      });
      toast.success("Transfer requested", "The supplying school must approve it before anything moves.");
      transfers.reload();
    } catch (err) {
      toast.error("Could not request", err instanceof Error ? err.message : undefined);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Resource redistribution"
        description="ATHENA suggests where surplus can meet a shortage. Nothing moves until a school administrator approves it."
      />

      <div className="space-y-6">
        <Card>
          <CardHeader
            title="Recommended matches"
            description={
              recommendations.data
                ? `Scored on shortfall coverage, distance, condition and urgency. Distance is estimated.`
                : undefined
            }
            action={<Badge tone="brand"><Recycle className="h-3.5 w-3.5" aria-hidden /> engine</Badge>}
          />
          <CardBody>
            {recommendations.loading ? <LoadingBlock label="Matching your shortages" /> : null}
            {recommendations.error ? (
              <ErrorState message={recommendations.error} onRetry={recommendations.reload} />
            ) : null}
            {recommendations.data && recommendations.data.recommendations.length === 0 ? (
              <EmptyState
                icon={<PackageCheck className="h-8 w-8" aria-hidden />}
                title="No matches needed"
                description="Either your inventory meets every stated need, or no other school has surplus of the same resource."
              />
            ) : null}

            <ul className="space-y-3">
              {(recommendations.data?.recommendations ?? []).map((match) => (
                <li key={`${match.resource_id}-${match.from_school_id}`} className="rounded-lg border border-line p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-ink">{match.resource_name}</p>
                      <p className="mt-1 flex flex-wrap items-center gap-1 text-sm text-muted">
                        {match.from_school_name}
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                        your school · {Math.round(match.distance_km)} km (estimated)
                      </p>
                      <p className="mt-1 text-xs text-muted">
                        {match.available} available · shortfall {match.shortfall} · condition {match.condition}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-sm font-semibold">{percent(match.match_score)}</p>
                      <p className="text-xs text-muted">match score</p>
                    </div>
                  </div>
                  <div className="mt-3 w-48">
                    <Progress value={match.match_score * 100} />
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      onClick={() => void request(match)}
                      loading={busyId === match.resource_id}
                    >
                      Request {Math.min(match.suggested_quantity, match.available)} units
                    </Button>
                    <details className="text-xs text-muted">
                      <summary className="cursor-pointer">Why this match?</summary>
                      <ul className="mt-1 space-y-0.5">
                        {Object.entries(match.match_factors).map(([key, value]) => (
                          <li key={key}>
                            {key}: {Math.round(Number(value) * 100)}%
                          </li>
                        ))}
                      </ul>
                    </details>
                  </div>
                </li>
              ))}
            </ul>
          </CardBody>
        </Card>

        <Card>
          <CardHeader title="Transfers" description="Every movement of stock, with its audit state." />
          <CardBody>
            {transfers.loading ? <LoadingBlock label="Loading transfers" /> : null}
            {transfers.error ? <ErrorState message={transfers.error} onRetry={transfers.reload} /> : null}
            {transfers.data && transfers.data.length === 0 ? (
              <EmptyState title="No transfers yet" description="Request a match above to begin." />
            ) : null}

            {transfers.data && transfers.data.length > 0 ? (
              <TableWrap>
                <thead>
                  <tr>
                    <Th>Resource</Th>
                    <Th>Route</Th>
                    <Th>Qty</Th>
                    <Th>Status</Th>
                    <Th>Created</Th>
                    <Th>Actions</Th>
                  </tr>
                </thead>
                <tbody>
                  {transfers.data.map((transfer) => (
                    <tr key={transfer.id}>
                      <Td className="font-medium">{transfer.resource_name}</Td>
                      <Td className="text-xs">
                        {transfer.from_school_name ?? transfer.from_school_id.slice(0, 8)} →{" "}
                        {transfer.to_school_name ?? transfer.to_school_id.slice(0, 8)}
                      </Td>
                      <Td>{transfer.quantity}</Td>
                      <Td>
                        <Badge tone={statusTone(transfer.status)}>{transfer.status.replace("_", " ")}</Badge>
                        {transfer.verified ? <p className="mt-1 text-xs text-success-600">verified</p> : null}
                      </Td>
                      <Td className="text-xs text-muted">{dateLabel(transfer.created_at)}</Td>
                      <Td>
                        <div className="flex flex-wrap gap-1">
                          {transfer.status === "approved" && !transfer.verified ? (
                            <Button size="sm" variant="secondary" onClick={() => void act(transfer.id, "verify")} loading={busyId === transfer.id}>
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden /> Verify
                            </Button>
                          ) : null}
                          {(transfer.status === "approved" || transfer.status === "in_transit") && transfer.verified ? (
                            <Button size="sm" onClick={() => void act(transfer.id, "complete")} loading={busyId === transfer.id}>
                              <Truck className="h-3.5 w-3.5" aria-hidden /> Complete
                            </Button>
                          ) : null}
                          {transfer.status === "requested" || transfer.status === "recommended" ? (
                            <>
                              <Button size="sm" variant="secondary" onClick={() => void act(transfer.id, "approve")} loading={busyId === transfer.id}>
                                Approve
                              </Button>
                              <Button size="sm" variant="ghost" onClick={() => void act(transfer.id, "reject")}>
                                Reject
                              </Button>
                            </>
                          ) : null}
                        </div>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </TableWrap>
            ) : null}
          </CardBody>
        </Card>

        <Alert tone="info" title="Complete only after the hand-over">
          Marking a transfer as verified records that the books physically changed hands. Only then can
          it be completed, which updates both schools&apos; inventory and the verified sustainability
          ledger.
        </Alert>
      </div>
    </>
  );
}
