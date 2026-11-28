"use client";

import { RefreshCw } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { AiJob } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { dateTimeLabel } from "@/lib/utils";

export default function JobsPage() {
  const toast = useToast();
  const [status, setStatus] = React.useState("");
  const { data, loading, error, reload } = useResource<AiJob[]>(
    () => api(`/platform/jobs?limit=100${status ? `&status=${status}` : ""}`),
    [status],
  );
  const [selected, setSelected] = React.useState<AiJob | null>(null);

  async function retry(job: AiJob) {
    try {
      await api(`/ai/jobs/${job.id}/retry`, { method: "POST" });
      toast.success("Job re-queued");
      reload();
    } catch (err) {
      toast.error("Could not retry", err instanceof Error ? err.message : undefined);
    }
  }

  return (
    <>
      <PageHeader
        title="Background jobs"
        description="Every AI and media operation, with provider, prompt version, cost and failure reason."
        actions={
          <div className="flex items-end gap-2">
            <div className="w-44">
              <label htmlFor="job-status" className="mb-1 block text-xs font-medium text-muted">
                Status
              </label>
              <Select id="job-status" value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="">All</option>
                <option value="queued">Queued</option>
                <option value="running">Running</option>
                <option value="succeeded">Succeeded</option>
                <option value="failed">Failed</option>
              </Select>
            </div>
            <Button variant="secondary" onClick={reload}>
              <RefreshCw className="h-4 w-4" aria-hidden /> Refresh
            </Button>
          </div>
        }
      />

      {loading ? <Card><LoadingBlock label="Loading jobs" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {data && data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState title="No jobs" description="Generation, translation and media jobs appear here." />
          </CardBody>
        </Card>
      ) : null}

      {data && data.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Kind</Th>
                <Th>Status</Th>
                <Th>Provider</Th>
                <Th>Prompt</Th>
                <Th>Tokens</Th>
                <Th>Cost</Th>
                <Th>Finished</Th>
                <Th><span className="sr-only">Actions</span></Th>
              </tr>
            </thead>
            <tbody>
              {data.map((job) => (
                <tr key={job.id}>
                  <Td className="font-medium">
                    <button type="button" className="underline" onClick={() => setSelected(job)}>
                      {job.kind.replace(/_/g, " ")}
                    </button>
                  </Td>
                  <Td>
                    <Badge tone={job.status === "succeeded" ? "success" : job.status === "failed" ? "danger" : "info"}>
                      {job.status}
                    </Badge>
                    {job.degraded ? <Badge tone="warning" className="ml-1">degraded</Badge> : null}
                  </Td>
                  <Td>{job.provider ?? "—"}</Td>
                  <Td className="text-xs">{job.prompt_version ?? "—"}</Td>
                  <Td className="text-xs">
                    {job.input_tokens} / {job.output_tokens}
                  </Td>
                  <Td className="text-xs">${job.cost_usd.toFixed(6)}</Td>
                  <Td className="text-xs text-muted">{dateTimeLabel(job.finished_at)}</Td>
                  <Td>
                    {job.status === "failed" ? (
                      <Button size="sm" variant="secondary" onClick={() => void retry(job)}>
                        Retry
                      </Button>
                    ) : null}
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}

      {selected ? (
        <Card className="mt-6">
          <CardHeader
            title={`Job ${selected.kind}`}
            description={`${selected.status} · ${selected.provider ?? "no provider"}`}
            action={<Button variant="ghost" size="sm" onClick={() => setSelected(null)}>Close</Button>}
          />
          <CardBody>
            {selected.error_message ? (
              <p className="mb-3 rounded border border-red-200 bg-danger-50 px-3 py-2 text-sm text-red-900">
                {selected.error_code}: {selected.error_message}
              </p>
            ) : null}
            <pre className="max-h-72 overflow-auto rounded bg-slate-50 p-3 text-xs">
              {JSON.stringify(selected.result ?? {}, null, 2)}
            </pre>
          </CardBody>
        </Card>
      ) : null}
    </>
  );
}
