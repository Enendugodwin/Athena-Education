"use client";

import { ClipboardList, Search } from "lucide-react";
import * as React from "react";

import { Badge, Card, CardBody, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { dateTimeLabel } from "@/lib/utils";

interface AuditEntry {
  id: string;
  action: string;
  school_id: string | null;
  actor_email: string | null;
  entity_type: string | null;
  entity_id: string | null;
  metadata: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export default function AuditPage() {
  const [action, setAction] = React.useState("");
  const [search, setSearch] = React.useState("");
  const { data, loading, error, reload } = useResource<AuditEntry[]>(
    () => api(`/platform/audit?limit=200${action ? `&action=${action}` : ""}`),
    [action],
  );

  const rows = React.useMemo(() => {
    const list = data ?? [];
    if (!search.trim()) return list;
    const needle = search.toLowerCase();
    return list.filter(
      (entry) =>
        entry.action.toLowerCase().includes(needle) ||
        (entry.actor_email ?? "").toLowerCase().includes(needle),
    );
  }, [data, search]);

  const actions = React.useMemo(
    () => Array.from(new Set((data ?? []).map((entry) => entry.action))).sort(),
    [data],
  );

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Append-only record of privileged actions. Personal identifiers are redacted from job payloads."
      />

      <Card className="mb-5">
        <CardBody className="flex flex-wrap items-end gap-3">
          <div className="min-w-56 flex-1">
            <label htmlFor="audit-search" className="mb-1 block text-sm font-medium">
              <Search className="mr-1 inline h-3.5 w-3.5" aria-hidden /> Search
            </label>
            <Input id="audit-search" value={search} onChange={(event) => setSearch(event.target.value)} />
          </div>
          <div className="w-56">
            <label htmlFor="audit-action" className="mb-1 block text-sm font-medium">
              Action
            </label>
            <Select id="audit-action" value={action} onChange={(event) => setAction(event.target.value)}>
              <option value="">All actions</option>
              {actions.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </Select>
          </div>
        </CardBody>
      </Card>

      {loading ? <Card><LoadingBlock label="Loading the audit trail" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {rows.length === 0 && !loading ? (
        <Card>
          <CardBody>
            <EmptyState icon={<ClipboardList className="h-8 w-8" aria-hidden />} title="No entries" />
          </CardBody>
        </Card>
      ) : null}

      {rows.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>When</Th>
                <Th>Action</Th>
                <Th>Actor</Th>
                <Th>Entity</Th>
                <Th>Details</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((entry) => (
                <tr key={entry.id}>
                  <Td className="whitespace-nowrap text-xs text-muted">{dateTimeLabel(entry.created_at)}</Td>
                  <Td><Badge tone="brand">{entry.action}</Badge></Td>
                  <Td className="text-xs">{entry.actor_email ?? "system"}</Td>
                  <Td className="text-xs">
                    {entry.entity_type}
                    {entry.entity_id ? ` · ${entry.entity_id.slice(0, 8)}…` : ""}
                  </Td>
                  <Td className="max-w-md text-xs text-muted">
                    {Object.keys(entry.metadata ?? {}).length
                      ? JSON.stringify(entry.metadata).slice(0, 160)
                      : "—"}
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}
    </>
  );
}
