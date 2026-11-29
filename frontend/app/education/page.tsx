"use client";

import { BookOpenCheck, Globe2, Search, Sparkles, TrendingUp, Users } from "lucide-react";
import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EvidenceCharts } from "@/components/evidence-charts";
import { Alert, Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, Stat, TableWrap, Td, Th } from "@/components/ui";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/controls";
import { api } from "@/lib/api";
import type {
  EducationCountry,
  EducationDataset,
  EducationIndicator,
  EducationOverview,
  GenderGapPayload,
  TrendPayload,
} from "@/lib/education-types";
import { useResource } from "@/lib/useResource";

const DEFAULT_COUNTRIES = ["NGA", "GHA", "KEN", "ZAF"];

export default function EducationIntelligencePage() {
  const overview = useResource<EducationOverview>(() => api("/education/overview"));
  const indicators = useResource<EducationIndicator[]>(() => api("/education/indicators"));
  const [indicator, setIndicator] = React.useState("no_formal_education_share");
  const [selected, setSelected] = React.useState<string[]>(DEFAULT_COUNTRIES);
  const [search, setSearch] = React.useState("");
  const [gapCountry, setGapCountry] = React.useState("NGA");

  const countries = useResource<EducationCountry[]>(
    () => api(`/education/countries?q=${encodeURIComponent(search)}&limit=60`),
    [search],
  );

  const trends = useResource<TrendPayload>(
    () => api(`/education/trends?indicator=${indicator}&country=${selected.join("&country=")}`),
    [indicator, selected.join(",")],
  );
  const gaps = useResource<GenderGapPayload>(
    () => api(`/education/gender-gaps?country=${gapCountry}&level=primary_net_enrolment`),
    [gapCountry],
  );
  const insights = useResource<{ insights: Array<Record<string, unknown>> }>(() => api("/education/insights"));
  const datasets = useResource<EducationDataset[]>(() => api("/education/datasets"));

  const activeIndicator = indicators.data?.find((item) => item.indicator_code === indicator);
  const unit = activeIndicator?.unit === "percent" ? "%" : activeIndicator?.unit === "persons" ? "" : activeIndicator?.unit ?? "";

  const chartData = React.useMemo(() => {
    const byYear = new Map<number, Record<string, number>>();
    for (const bucket of trends.data?.series ?? []) {
      for (const point of bucket.points) {
        const row = byYear.get(point.year) ?? { year: point.year };
        row[bucket.country_code] = point.value;
        byYear.set(point.year, row);
      }
    }
    return [...byYear.values()].sort((a, b) => (a.year as number) - (b.year as number));
  }, [trends.data]);

  function toggleCountry(code: string) {
    setSelected((current) =>
      current.includes(code)
        ? current.filter((item) => item !== code)
        : current.length >= 5
          ? current
          : [...current, code],
    );
  }

  return (
    <>
      <PageHeader
        title="Education Intelligence"
        description="National and international education indicators from the organizer datasets. Aggregate statistics about countries — never individual learners."
        actions={
          overview.data ? (
            <Badge tone="brand">
              <Globe2 className="h-3.5 w-3.5" aria-hidden /> {overview.data.countries} countries
            </Badge>
          ) : null
        }
      />

      {overview.loading ? <Card><LoadingBlock label="Loading indicators" /></Card> : null}
      {overview.error ? <ErrorState message={overview.error} onRetry={overview.reload} /> : null}

      <div className="space-y-6">
        {overview.data ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Datasets imported" value={overview.data.datasets} hint={`Last import ${overview.data.last_import ? new Date(overview.data.last_import).toLocaleDateString() : "—"}`} />
            <Stat label="Observations" value={overview.data.observations.toLocaleString()} hint={overview.data.year_range[0] ? `${overview.data.year_range[0]}–${overview.data.year_range[1]}` : ""} />
            <Stat label="Entities" value={overview.data.entities} hint={`${overview.data.countries} countries`} />
            <Stat label="Indicators" value={overview.data.indicators} />
          </div>
        ) : null}

        <EvidenceCharts embedded />

        <Tabs defaultValue="explore">
          <TabsList>
            <TabsTrigger value="explore">Explore</TabsTrigger>
            <TabsTrigger value="gender">Gender equity</TabsTrigger>
            <TabsTrigger value="insights">Insights</TabsTrigger>
            <TabsTrigger value="analyst">AI analyst</TabsTrigger>
            <TabsTrigger value="quality">Data quality</TabsTrigger>
          </TabsList>

          <TabsContent value="explore">
            <div className="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
              <Card className="h-fit">
                <CardHeader title="Countries" description="Choose up to five to compare." />
                <CardBody className="space-y-3">
                  <label htmlFor="country-search" className="sr-only">Search countries</label>
                  <div className="flex items-center gap-2">
                    <Search className="h-4 w-4 text-muted" aria-hidden />
                    <Input id="country-search" placeholder="Search…" value={search} onChange={(event) => setSearch(event.target.value)} />
                  </div>
                  <div className="max-h-72 space-y-1 overflow-y-auto">
                    {(countries.data ?? []).map((country) => {
                      const active = selected.includes(country.country_code);
                      return (
                        <button
                          key={country.country_code}
                          type="button"
                          onClick={() => toggleCountry(country.country_code)}
                          aria-pressed={active}
                          className={`flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-sm ${
                            active ? "bg-brand-50 text-brand-700" : "hover:bg-slate-50"
                          }`}
                        >
                          <span className="truncate">{country.country_name}</span>
                          <span className="ml-2 shrink-0 text-xs text-muted">{country.country_code}</span>
                        </button>
                      );
                    })}
                  </div>
                  {selected.length ? (
                    <Button variant="ghost" size="sm" onClick={() => setSelected([])}>Clear selection</Button>
                  ) : null}
                </CardBody>
              </Card>

              <div className="space-y-4">
                <Card>
                  <CardHeader
                    title={activeIndicator?.indicator_name ?? "Indicator"}
                    description={activeIndicator?.description ?? "Select an indicator to plot."}
                    action={
                      <Select value={indicator} onChange={(event) => setIndicator(event.target.value)} className="min-w-64" aria-label="Indicator">
                        {(indicators.data ?? []).map((item) => (
                          <option key={item.indicator_code} value={item.indicator_code}>
                            {item.indicator_name}
                          </option>
                        ))}
                      </Select>
                    }
                  />
                  <CardBody>
                    {trends.loading ? <LoadingBlock label="Loading observations" /> : null}
                    {trends.error ? <ErrorState message={trends.error} onRetry={trends.reload} /> : null}
                    {!trends.loading && chartData.length === 0 ? (
                      <EmptyState icon={<TrendingUp className="h-8 w-8" aria-hidden />} title="No observations" description="This indicator has no data for the selected countries." />
                    ) : null}
                    {chartData.length > 0 ? (
                      <div className="h-72 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={chartData} margin={{ top: 8, right: 12, bottom: 8, left: -12 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#e3e7ef" />
                            <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                            <YAxis tick={{ fontSize: 11 }} unit={unit === "%" ? "%" : ""} />
                            <Tooltip formatter={(value: unknown) => [`${value} ${unit}`, ""]} contentStyle={{ borderRadius: 8, fontSize: 12 }} />
                            {selected.map((code, index) => (
                              <Line key={code} type="monotone" dataKey={code} name={code} stroke={["#4f46e5", "#0ea5e9", "#15803d", "#b45309", "#be123c"][index % 5]} strokeWidth={2} dot={false} connectNulls={false} />
                            ))}
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    ) : null}
                    <p className="mt-2 text-xs text-muted">
                      Missing years are absent, never zero. {activeIndicator?.measurement_type ? `Measured as ${activeIndicator.measurement_type.replace(/_/g, " ")}.` : ""}
                    </p>
                  </CardBody>
                </Card>

                <Card>
                  <CardHeader title="Latest observations" description="Exact values behind the chart." />
                  <CardBody>
                    <TableWrap>
                      <thead>
                        <tr><Th>Country</Th><Th>Latest year</Th><Th>Value</Th><Th>Change</Th></tr>
                      </thead>
                      <tbody>
                        {(trends.data?.series ?? []).map((bucket) => (
                          <tr key={bucket.country_code}>
                            <Td className="font-medium">{bucket.country_name}</Td>
                            <Td>{bucket.latest?.year ?? "—"}</Td>
                            <Td>{bucket.latest ? `${bucket.latest.value} ${unit}` : "—"}</Td>
                            <Td className={bucket.change && bucket.change > 0 ? "text-success-600" : bucket.change && bucket.change < 0 ? "text-danger-600" : ""}>
                              {bucket.change === null ? "—" : `${bucket.change > 0 ? "+" : ""}${bucket.change}`}
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </TableWrap>
                  </CardBody>
                </Card>
              </div>
            </div>
          </TabsContent>

          <TabsContent value="gender">
            <Card>
              <CardHeader
                title="Gender enrolment gap"
                description="Female minus male, in the indicator's own unit. A difference is not a verdict on equality."
                action={
                  <Select value={gapCountry} onChange={(event) => setGapCountry(event.target.value)} aria-label="Country" className="min-w-48">
                    {(countries.data ?? []).slice(0, 200).map((country) => (
                      <option key={country.country_code} value={country.country_code}>{country.country_name}</option>
                    ))}
                  </Select>
                }
              />
              <CardBody>
                {gaps.loading ? <LoadingBlock label="Calculating gap" /> : null}
                {gaps.error ? <ErrorState message={gaps.error} onRetry={gaps.reload} /> : null}
                {gaps.data && gaps.data.points?.length ? (
                  <>
                    <div className="h-64 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={gaps.data.points.slice(-12)} margin={{ top: 8, right: 12, bottom: 8, left: -16 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e3e7ef" />
                          <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                          <YAxis tick={{ fontSize: 11 }} />
                          <Tooltip contentStyle={{ borderRadius: 8, fontSize: 12 }} />
                          <Bar dataKey="female" name="Female" fill="#4f46e5" radius={[3, 3, 0, 0]} />
                          <Bar dataKey="male" name="Male" fill="#94a3b8" radius={[3, 3, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                    <p className="mt-3 text-sm">
                      {gaps.data.latest ? (
                        <>
                          Latest observed gap ({gaps.data.latest.year}):{" "}
                          <strong>{gaps.data.latest.gap > 0 ? "+" : ""}{gaps.data.latest.gap}</strong>{" "}
                          {gaps.data.unit}, favouring <strong>{gaps.data.latest.favours}</strong>.
                        </>
                      ) : null}
                    </p>
                    <p className="mt-1 text-xs text-muted">{gaps.data.caveat}</p>
                  </>
                ) : null}
                {gaps.data && !gaps.data.points?.length && !gaps.loading ? (
                  <EmptyState title="No paired observations" description="This country has no year where both female and male values exist, so a gap cannot be computed." />
                ) : null}
              </CardBody>
            </Card>
          </TabsContent>

          <TabsContent value="insights">
            <Card>
              <CardHeader title="Computed insights" description="Deterministic calculations over the stored observations." />
              <CardBody>
                {insights.loading ? <LoadingBlock label="Computing insights" /> : null}
                {insights.error ? <ErrorState message={insights.error} onRetry={insights.reload} /> : null}
                {!insights.loading && !insights.error && !(insights.data?.insights.length ?? 0) ? (
                  <EmptyState
                    title="No computed insights"
                    description="Insights appear when the stored observations support a comparison between countries."
                  />
                ) : null}
                <ul className="space-y-3">
                  {(insights.data?.insights ?? []).map((insight, index) => (
                    <li key={index} className="rounded-lg border border-line p-3">
                      <p className="text-sm font-semibold text-ink">{String(insight.title)}</p>
                      <p className="mt-1 text-sm text-slate-700">{String(insight.description)}</p>
                      <p className="mt-1 text-xs text-muted">Method: {String(insight.methodology)} · confidence {String(insight.confidence)}</p>
                    </li>
                  ))}
                </ul>
              </CardBody>
            </Card>
          </TabsContent>

          <TabsContent value="analyst">
            <AnalystPanel countries={selected} />
          </TabsContent>

          <TabsContent value="quality">
            <Card>
              <CardHeader
                title="Datasets"
                description="Provenance, counts and known gaps recorded when each file was imported."
                action={datasets.data ? <Badge tone="info">{datasets.data.length} files</Badge> : null}
              />
              <CardBody className="space-y-4">
                {datasets.loading ? <LoadingBlock label="Loading dataset provenance" /> : null}
                {datasets.error ? <ErrorState message={datasets.error} onRetry={datasets.reload} /> : null}
                {datasets.data && datasets.data.length === 0 ? (
                  <EmptyState
                    title="No datasets imported"
                    description="Run the import command, or the platform-admin import endpoint, to populate the registry."
                  />
                ) : null}
                {datasets.data?.length ? (
                  <>
                    <TableWrap>
                      <thead>
                        <tr>
                          <Th>Dataset</Th>
                          <Th>Source file</Th>
                          <Th>Rows</Th>
                          <Th>Accepted</Th>
                          <Th>Missing</Th>
                          <Th>Status</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {datasets.data.map((row) => (
                          <tr key={row.dataset_name}>
                            <Td className="font-medium">{row.dataset_name}</Td>
                            <Td className="text-xs text-muted">{row.original_filename}</Td>
                            <Td>{row.record_count.toLocaleString()}</Td>
                            <Td>{row.accepted_count.toLocaleString()}</Td>
                            <Td>{row.missing_value_count.toLocaleString()}</Td>
                            <Td>
                              <Badge
                                tone={
                                  row.import_status === "succeeded"
                                    ? "success"
                                    : row.import_status === "failed"
                                      ? "danger"
                                      : "warning"
                                }
                              >
                                {row.import_status}
                              </Badge>
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </TableWrap>

                    <ul className="space-y-1 text-xs text-muted">
                      {datasets.data.map((row) => (
                        <li key={row.dataset_name}>
                          <span className="font-medium text-ink">{row.dataset_name}</span> · checksum{" "}
                          <code>{row.checksum.slice(0, 12)}…</code> · imported{" "}
                          {row.imported_at ? new Date(row.imported_at).toLocaleString() : "—"} · missing codes{" "}
                          {row.quality_report?.missing_codes ?? 0} · unresolved entities{" "}
                          {row.quality_report?.unresolved_entities?.length ?? 0}
                        </li>
                      ))}
                    </ul>

                    <Alert tone="info" title="Licence not stated">
                      {datasets.data[0]?.licence ??
                        "Confirm reuse terms with the organizer before public redistribution."}
                    </Alert>
                  </>
                ) : null}
              </CardBody>
            </Card>
          </TabsContent>
        </Tabs>
      </div>
    </>
  );
}

function AnalystPanel({ countries }: { countries: string[] }) {
  const [question, setQuestion] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [turns, setTurns] = React.useState<Array<{ q: string; a: string; evidence: string[] }>>([]);
  const [error, setError] = React.useState<string | null>(null);

  async function ask(event: React.FormEvent) {
    event.preventDefault();
    if (!question.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const response = await api<{ answer: string; evidence: string[] }>("/education/analyst/query", {
        method: "POST",
        body: { question, country_codes: countries },
      });
      setTurns((current) => [...current, { q: question, a: response.answer, evidence: response.evidence }]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "The analyst could not answer");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader
        title="AI education analyst"
        description="Answers are computed from the stored observations; the model only explains them."
        action={<Badge tone="brand"><Sparkles className="h-3.5 w-3.5" aria-hidden /> grounded</Badge>}
      />
      <CardBody className="space-y-4">
        {turns.length === 0 ? (
          <EmptyState
            icon={<Users className="h-8 w-8" aria-hidden />}
            title="Ask about the indicators"
            description="For example: how has formal education participation changed, or which country has the largest primary enrolment gap?"
          />
        ) : null}
        {turns.map((turn, index) => (
          <div key={index} className="rounded-lg border border-line p-3">
            <p className="text-sm font-semibold">{turn.q}</p>
            <p className="mt-1 whitespace-pre-line text-sm text-slate-700">{turn.a}</p>
            {turn.evidence.length ? (
              <details className="mt-2">
                <summary className="cursor-pointer text-xs font-medium text-brand-700">
                  Underlying observations ({turn.evidence.length})
                </summary>
                <ul className="mt-1 space-y-0.5 text-xs text-muted">
                  {turn.evidence.map((line) => <li key={line}>{line}</li>)}
                </ul>
              </details>
            ) : null}
          </div>
        ))}
        {error ? <ErrorState message={error} /> : null}
        <form onSubmit={ask} className="flex flex-col gap-2 sm:flex-row">
          <label htmlFor="analyst-question" className="sr-only">Question</label>
          <Input
            id="analyst-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="e.g. What does learning-adjusted schooling mean for Nigeria?"
            className="flex-1"
          />
          <Button type="submit" loading={busy} disabled={!question.trim()}>
            <BookOpenCheck className="h-4 w-4" aria-hidden /> Ask
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}

