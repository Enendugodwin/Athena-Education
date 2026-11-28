"use client";

import { Cpu, ShieldCheck } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Card, CardBody, CardHeader, ErrorState, LoadingBlock, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import type { AiProvider } from "@/lib/types";
import { useResource } from "@/lib/useResource";

interface ProviderPayload {
  ai_mode: string;
  providers: AiProvider[];
}

export default function ProvidersPage() {
  const { data, loading, error, reload } = useResource<ProviderPayload>(() => api("/ai/providers"));

  return (
    <>
      <PageHeader
        title="AI providers"
        description="What is configured, what it may be used for, and where data would go."
      />

      <div className="mb-5">
        <Alert tone="info" title="Keys live on the server only">
          Provider credentials are read from the backend environment. They are never sent to a browser,
          never embedded in the frontend bundle and never returned by this API.
        </Alert>
      </div>

      {loading ? <Card><LoadingBlock label="Checking providers" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      <div className="grid gap-4 md:grid-cols-2">
        {(data?.providers ?? []).map((provider) => (
          <Card key={provider.key}>
            <CardHeader
              title={provider.display_name}
              description={provider.privacy_tier === "local" ? "Runs inside your infrastructure" : "External provider"}
              level={2}
              action={
                <Badge tone={provider.configured ? "success" : "warning"}>
                  {provider.configured ? "configured" : "not configured"}
                </Badge>
              }
            />
            <CardBody className="space-y-3">
              <div className="flex flex-wrap gap-1">
                {provider.capabilities.map((capability) => (
                  <Badge key={capability}>{capability}</Badge>
                ))}
              </div>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <div>
                  <dt className="text-xs uppercase tracking-wide text-muted">Mode</dt>
                  <dd>{data?.ai_mode}</dd>
                </div>
                <div>
                  <dt className="text-xs uppercase tracking-wide text-muted">Health</dt>
                  <dd>{provider.health}</dd>
                </div>
              </dl>
              {provider.privacy_tier === "external" ? (
                <p className="flex items-start gap-2 text-xs text-muted">
                  <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                  Lesson text may leave your infrastructure. Learner names, emails and identifiers are
                  redacted from every AI job payload before it is sent.
                </p>
              ) : (
                <p className="flex items-start gap-2 text-xs text-muted">
                  <Cpu className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                  Suitable when school policy requires all processing to stay on-site.
                </p>
              )}
            </CardBody>
          </Card>
        ))}
      </div>

      <Card className="mt-6">
        <CardHeader title="How to enable a provider" />
        <CardBody>
          <ol className="list-decimal space-y-2 pl-5 text-sm text-muted">
            <li>
              Set the key in the backend environment, for example{" "}
              <code className="rounded bg-slate-100 px-1 py-0.5">OPENAI_API_KEY</code> or{" "}
              <code className="rounded bg-slate-100 px-1 py-0.5">ANTHROPIC_API_KEY</code>.
            </li>
            <li>
              Restart the API and the worker so the new configuration is loaded.
            </li>
            <li>
              Return to this page: the provider will show as configured and jobs will start recording
              its model, latency and cost.
            </li>
          </ol>
        </CardBody>
      </Card>
    </>
  );
}
