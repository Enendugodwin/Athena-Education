"use client";

import { Languages, Search } from "lucide-react";
import * as React from "react";

import { Alert, Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { LanguageDetail } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { severityTone } from "@/lib/utils";

const CAPABILITY_LABEL: Record<string, string> = {
  text_translation: "Text translation",
  text_to_speech: "Text to speech",
  speech_recognition: "Speech recognition",
  content_validation: "Content validation",
  sign_language: "Sign language",
  human_reviewers: "Human reviewers",
};

export default function PlatformLanguagesPage() {
  const { data, loading, error, reload } = useResource<LanguageDetail[]>(() => api("/platform/languages"));
  const [search, setSearch] = React.useState("");
  const [priorityOnly, setPriorityOnly] = React.useState("all");

  const rows = React.useMemo(() => {
    let list = data ?? [];
    if (priorityOnly === "priority") list = list.filter((language) => language.is_priority);
    if (search.trim()) {
      const needle = search.toLowerCase();
      list = list.filter(
        (language) =>
          language.name.toLowerCase().includes(needle) ||
          language.native_name.toLowerCase().includes(needle) ||
          language.code.includes(needle),
      );
    }
    return list;
  }, [data, search, priorityOnly]);

  return (
    <>
      <PageHeader
        title="Language registry"
        description="A language being listed never implies full support. Each capability is tracked and reported separately."
        actions={<Badge tone="brand"><Languages className="h-3.5 w-3.5" aria-hidden /> {data?.length ?? 0} languages</Badge>}
      />

      <div className="mb-5">
        <Alert tone="info" title="Declared vs available">
          “Declared” is what has been validated for the language. Availability also depends on which
          providers are configured on this deployment — the API reports both, and the learner-facing
          UI only ever claims what is actually available.
        </Alert>
      </div>

      <Card className="mb-5">
        <CardBody className="flex flex-wrap items-end gap-3">
          <div className="min-w-56 flex-1">
            <label htmlFor="language-search" className="mb-1 block text-sm font-medium">
              <Search className="mr-1 inline h-3.5 w-3.5" aria-hidden /> Find a language
            </label>
            <Input id="language-search" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <div className="w-52">
            <label htmlFor="priority-filter" className="mb-1 block text-sm font-medium">
              Scope
            </label>
            <Select id="priority-filter" value={priorityOnly} onChange={(event) => setPriorityOnly(event.target.value)}>
              <option value="all">All languages</option>
              <option value="priority">Priority languages only</option>
            </Select>
          </div>
        </CardBody>
      </Card>

      {loading ? <Card><LoadingBlock label="Loading the registry" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {rows.length === 0 && !loading ? (
        <Card>
          <CardBody>
            <EmptyState title="No languages match" description="Try a different search." />
          </CardBody>
        </Card>
      ) : null}

      {rows.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Language</Th>
                <Th>Direction</Th>
                {Object.keys(CAPABILITY_LABEL).map((capability) => (
                  <Th key={capability}>{CAPABILITY_LABEL[capability]}</Th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((language) => {
                const capabilities = Object.fromEntries(
                  language.capabilities.map((capability) => [capability.capability, capability]),
                );
                return (
                  <tr key={language.code}>
                    <Td>
                      <p className="font-medium">
                        {language.name} {language.is_priority ? <Badge tone="brand" className="ml-1">priority</Badge> : null}
                      </p>
                      <p className="text-xs text-muted" dir={language.direction}>
                        {language.native_name} · {language.code} · {language.script}
                      </p>
                    </Td>
                    <Td>{language.direction}</Td>
                    {Object.keys(CAPABILITY_LABEL).map((capability) => {
                      const entry = capabilities[capability];
                      return (
                        <Td key={capability}>
                          {entry ? (
                            <Badge tone={severityTone(entry.declared_level)}>
                              {entry.declared_level.replace("level_", "L")}
                            </Badge>
                          ) : (
                            <span className="text-xs text-muted">—</span>
                          )}
                        </Td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}
    </>
  );
}
