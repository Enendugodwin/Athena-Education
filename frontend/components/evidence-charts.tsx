"use client";

import { ExternalLink } from "lucide-react";

import { Badge, Card, CardBody, CardHeader } from "@/components/ui";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/controls";

/**
 * Static evidence visuals rendered from the organizer CSVs.
 *
 * They are snapshots, not live queries: the interactive indicator explorer lives
 * in Education Intelligence. Each chart states its own limits — in particular the
 * projection is a trend baseline, not a validated forecast.
 */
const CHARTS = [
  {
    src: "/charts/01-observed-indicators.svg",
    tab: "Observed data",
    title: "What the data shows",
    description:
      "Formal-education share since 1820, world out-of-school numbers, learning-adjusted years, and primary enrolment gender gaps — observed values only.",
    alt: "Four-panel chart: world population with some formal education 1820 to 2020, world out-of-school children 1970 to 2019, learning-adjusted years by country, and primary enrolment gender gaps by country year.",
    width: 1600,
    height: 1040,
    tag: "Observed data",
  },
  {
    src: "/charts/02-athena-solution-map.svg",
    tab: "Solution map",
    title: "How ATHENA responds",
    description:
      "The five-stage path from imported evidence to teaching, learner support and verified resource reuse — with the claims ATHENA deliberately does not make.",
    alt: "Five-stage flow: evidence, analysis, teaching, support and resources, followed by three user journeys and a panel of deliberate boundaries.",
    width: 1600,
    height: 1000,
    tag: "Solution map",
  },
  {
    src: "/charts/03-out-of-school-projection.svg",
    tab: "Baseline 2030",
    title: "Planning baseline to 2030",
    description:
      "A linear extrapolation of the most recent decade with a 90% prediction band, shown beside a no-change scenario. Illustrative — not a validated forecast.",
    alt: "Line chart of observed world out-of-school totals from 2000 to 2019, a dashed trend projection to 2030 near 231 million, a shaded 90 percent band, and a horizontal no-change scenario.",
    width: 1520,
    height: 940,
    tag: "Illustrative projection",
  },
];

export function EvidenceCharts({ embedded = false }: { embedded?: boolean }) {
  return (
    <Card>
      <CardHeader
        title="Evidence & impact"
        description={
          embedded
            ? "Three views rendered from the four organizer datasets. Observations and projections are labelled separately."
            : "Three views rendered from the four organizer datasets. Observations and projections are labelled separately; the interactive explorer is in Education Intelligence."
        }
        action={<Badge tone="info">Rendered from the organizer CSVs</Badge>}
      />
      <CardBody>
        <Tabs defaultValue={CHARTS[0].src}>
          <TabsList>
            {CHARTS.map((chart) => (
              <TabsTrigger key={chart.src} value={chart.src}>
                {chart.tab}
              </TabsTrigger>
            ))}
          </TabsList>

          {CHARTS.map((chart) => (
            <TabsContent key={chart.src} value={chart.src}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold text-ink">{chart.title}</h3>
                  <p className="mt-1 max-w-3xl text-xs text-muted">{chart.description}</p>
                </div>
                <a
                  href={chart.src}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 underline underline-offset-2"
                >
                  Full size <ExternalLink className="h-3.5 w-3.5" aria-hidden />
                </a>
              </div>

              <a
                href={chart.src}
                target="_blank"
                rel="noreferrer"
                className="mt-3 block rounded-lg focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-700"
                aria-label={`Open ${chart.title} full size`}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={chart.src}
                  alt={chart.alt}
                  width={chart.width}
                  height={chart.height}
                  loading="lazy"
                  className="h-auto w-full rounded-lg border border-line bg-white"
                />
              </a>

              <p className="mt-2 text-xs text-muted">
                {chart.tag} · Static snapshot rendered from the imported datasets.
              </p>
            </TabsContent>
          ))}
        </Tabs>

        <p className="mt-4 border-t border-line pt-3 text-xs text-muted">
          Rendered from 12,913 source rows. Blank cells are excluded, never treated as zero. The
          dataset licence is not stated in the supplied files; confirm reuse terms with the organizer
          before public redistribution.{embedded ? null : (
            <>
              {" "}Live filtering and comparisons are in{" "}
              <a href="/education" className="underline">
                Education Intelligence
              </a>
              .
            </>
          )}
        </p>
      </CardBody>
    </Card>
  );
}
