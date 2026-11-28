"use client";

import { Activity, Building2, Cpu, ListChecks } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Card, CardBody, CardHeader, ErrorState, LoadingBlock, PageHeader, Stat, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { AiJob } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { relativeTime } from "@/lib/utils";

interface Overview {
  schools: number;
  users: number;
  students: number;
  lessons: { total: number; published: number };
  ai_jobs: { total: number; failed: number; cost_usd: number };
  transfers: number;
  ai_mode: string;
  system: {
    ai_mode: string;
    providers: Array<{ key: string; display_name: string; configured: boolean; privacy_tier: string }>;
  };
}

export default function PlatformOverview() {
  const overview = useResource<Overview>(() => api("/platform/overview"));
  const jobs = useResource<AiJob[]>(() => api("/platform/jobs?limit=8"));
  const health = useResource<Record<string, string | boolean>>(() => api("/platform/health"));

  return (
    <>
      <PageHeader
        title="Platform overview"
        description="Everything the deployment can and cannot currently do."
      />

      {overview.loading ? <Card><LoadingBlock label="Loading platform status" /></Card> : null}
      {overview.error ? <ErrorState message={overview.error} onRetry={overview.reload} /> : null}

      {overview.data ? (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Schools" value={overview.data.schools} />
            <Stat label="Users" value={overview.data.users} hint={`${overview.data.students} learner records`} />
            <Stat
              label="Lessons"
              value={overview.data.lessons.total}
              hint={`${overview.data.lessons.published} published`}
            />
            <Stat
              label="AI jobs"
              value={overview.data.ai_jobs.total}
              hint={`${overview.data.ai_jobs.failed} failed Â· $${overview.data.ai_jobs.cost_usd.toFixed(4)}`}
            />
          </div>

          {overview.data.system.ai_mode !== "live" &&
          !overview.data.system.providers.some((p) => p.configured && p.key !== "offline-demo") ? (
            <Alert tone="warning" title="Running without a language model">
              The offline content engine is serving generation and translation. Content is curated or
              templated and clearly labelled. Configure a provider under <strong>AI providers</strong>{" "}
              to enable real generation.
            </Alert>
          ) : null}

          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader
                title="Recent AI jobs"
                description="Provider, prompt version, latency and cost for every operation."
                action={<Badge tone="brand"><ListChecks className="h-3.5 w-3.5" aria-hidden /> live</Badge>}
              />
              <CardBody>
                {!jobs.data || jobs.data.length === 0 ? (
                  <p className="text-sm text-muted">No AI jobs yet.</p>
                ) : (
                  <TableWrap>
                    <thead>
                      <tr>
                        <Th>Kind</Th>
                        <Th>Provider</Th>
                        <Th>Status</Th>
                        <Th>Latency</Th>
                        <Th>When</Th>
                      </tr>
                    </thead>
                    <tbody>
                      {jobs.data.map((job) => (
                        <tr key={job.id}>
                          <Td className="font-medium">{job.kind.replace(/_/g, " ")}</Td>
                          <Td>
                            {job.provider ?? "â€”"}
                            {job.degraded ? <Badge tone="warning" className="ml-2">degraded</Badge> : null}
                          </Td>
                          <Td>
                            <Badge tone={job.status === "succeeded" ? "success" : job.status === "failed" ? "danger" : "info"}>
                              {job.status}
                            </Badge>
                          </Td>
                          <Td>{job.latency_ms} ms</Td>
                          <Td className="text-xs text-muted">{relativeTime(job.created_at)}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </TableWrap>
                )}
              </CardBody>
            </Card>

            <div className="space-y-4">
              <Card>
                <CardHeader title="Dependencies" level={2} />
                <CardBody>
                  {health.data ? (
                    <ul className="space-y-2 text-sm">
                      {Object.entries(health.data).map(([key, value]) => (
                        <li key={key} className="flex items-center justify-between gap-2">
                          <span className="text-muted">{key.replace(/_/g, " ")}</span>
                          <Badge tone={String(value) === "ok" || value === true ? "success" : value === "down" ? "danger" : "warning"}>
                            {String(value)}
                          </Badge>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-muted">Checkingâ€¦</p>
                  )}
                </CardBody>
              </Card>

              <Card>
                <CardHeader title="Providers" level={2} action={<Cpu className="h-4 w-4 text-muted" aria-hidden />} />
                <CardBody>
                  <ul className="space-y-2 text-sm">
                    {overview.data.system.providers.map((provider) => (
                      <li key={provider.key} className="flex items-center justify-between gap-2">
                        <span>{provider.display_name}</span>
                        <Badge tone={provider.configured ? "success" : "neutral"}>
                          {provider.configured ? "configured" : "not configured"}
                        </Badge>
                      </li>
                    ))}
                  </ul>
                </CardBody>
              </Card>
            </div>
          </div>

          <Card>
            <CardHeader title="Network" description="Schools and redistribution activity." action={<Building2 className="h-4 w-4 text-muted" aria-hidden />} />
            <CardBody className="flex flex-wrap gap-6">
              <p className="flex items-center gap-2 text-sm">
                <Building2 className="h-4 w-4 text-muted" aria-hidden />
                {overview.data.schools} schools
              </p>
              <p className="flex items-center gap-2 text-sm">
                <Activity className="h-4 w-4 text-muted" aria-hidden />
                {overview.data.transfers} transfers recorded
              </p>
            </CardBody>
          </Card>
        </div>
      ) : null}
    </>
  );
}

