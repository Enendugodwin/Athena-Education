"use client";

import { Building2, Search } from "lucide-react";
import * as React from "react";

import { Badge, Card, CardBody, CardHeader, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import type { School } from "@/lib/types";
import { useResource } from "@/lib/useResource";

export default function PlatformSchoolsPage() {
  const { data, loading, error, reload } = useResource<School[]>(() => api("/platform/schools"));
  const [search, setSearch] = React.useState("");

  const rows = React.useMemo(() => {
    const list = data ?? [];
    if (!search.trim()) return list;
    const needle = search.toLowerCase();
    return list.filter((school) => school.name.toLowerCase().includes(needle));
  }, [data, search]);

  return (
    <>
      <PageHeader
        title="Schools"
        description="Every tenant on this deployment. Data is isolated per school by row-level security."
      />

      <Card className="mb-5">
        <CardBody>
          <label htmlFor="school-search" className="mb-1 block text-sm font-medium">
            <Search className="mr-1 inline h-3.5 w-3.5" aria-hidden /> Find a school
          </label>
          <Input id="school-search" value={search} onChange={(event) => setSearch(event.target.value)} />
        </CardBody>
      </Card>

      {loading ? <Card><LoadingBlock label="Loading schools" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {rows.length === 0 && !loading ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<Building2 className="h-8 w-8" aria-hidden />}
              title="No schools found"
              description="A school is created when an administrator signs up."
            />
          </CardBody>
        </Card>
      ) : null}

      {rows.length > 0 ? (
        <Card>
          <CardHeader title={`${rows.length} school(s)`} />
          <TableWrap>
            <thead>
              <tr>
                <Th>School</Th>
                <Th>Country</Th>
                <Th>Members</Th>
                <Th>Lessons</Th>
                <Th>Language</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((school) => (
                <tr key={school.id}>
                  <Td>
                    <p className="font-medium">{school.name}</p>
                    <p className="text-xs text-muted">{school.slug}</p>
                  </Td>
                  <Td>{school.country}</Td>
                  <Td>{school.members ?? 0}</Td>
                  <Td>{school.lessons ?? 0}</Td>
                  <Td>{school.default_language.toUpperCase()}</Td>
                  <Td>{school.is_active ? <Badge tone="success">active</Badge> : <Badge>inactive</Badge>}</Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}
    </>
  );
}
