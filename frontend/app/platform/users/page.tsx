"use client";

import { Search, UserCog } from "lucide-react";
import * as React from "react";

import { Badge, Card, CardBody, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { dateLabel } from "@/lib/utils";

interface PlatformUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  preferred_language: string;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
  memberships: Array<{ school_id: string; role: string }>;
}

export default function PlatformUsersPage() {
  const { data, loading, error, reload } = useResource<PlatformUser[]>(() => api("/platform/users"));
  const [search, setSearch] = React.useState("");

  const rows = React.useMemo(() => {
    const list = data ?? [];
    if (!search.trim()) return list;
    const needle = search.toLowerCase();
    return list.filter(
      (user) =>
        user.email.toLowerCase().includes(needle) || user.full_name.toLowerCase().includes(needle),
    );
  }, [data, search]);

  return (
    <>
      <PageHeader
        title="Users"
        description="Every account on this deployment, with the schools it belongs to."
      />

      <Card className="mb-5">
        <CardBody>
          <label htmlFor="user-search" className="mb-1 block text-sm font-medium">
            <Search className="mr-1 inline h-3.5 w-3.5" aria-hidden /> Find a user
          </label>
          <Input id="user-search" value={search} onChange={(event) => setSearch(event.target.value)} />
        </CardBody>
      </Card>

      {loading ? <Card><LoadingBlock label="Loading users" /></Card> : null}
      {error ? <ErrorState message={error} onRetry={reload} /> : null}

      {rows.length === 0 && !loading ? (
        <Card>
          <CardBody>
            <EmptyState icon={<UserCog className="h-8 w-8" aria-hidden />} title="No users found" />
          </CardBody>
        </Card>
      ) : null}

      {rows.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Name</Th>
                <Th>Email</Th>
                <Th>Role</Th>
                <Th>Schools</Th>
                <Th>Last sign-in</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {rows.map((user) => (
                <tr key={user.id}>
                  <Td className="font-medium">{user.full_name}</Td>
                  <Td className="text-xs">{user.email}</Td>
                  <Td><Badge tone="brand">{user.role.replace("_", " ")}</Badge></Td>
                  <Td>{user.memberships.length}</Td>
                  <Td className="text-xs text-muted">{dateLabel(user.last_login_at)}</Td>
                  <Td>{user.is_active ? <Badge tone="success">active</Badge> : <Badge>inactive</Badge>}</Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}
    </>
  );
}
