"use client";

import { Plus, UserCog, Users } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, Dialog, DialogContent, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { StudentRecord } from "@/lib/types";
import { useResource } from "@/lib/useResource";

interface StaffUser {
  id: string;
  email: string;
  full_name: string;
  role: string;
  preferred_language: string;
  is_active: boolean;
  membership_role?: string;
  status?: string;
  last_login_at: string | null;
}

export default function AdminPeoplePage() {
  const toast = useToast();
  const [tab, setTab] = React.useState<"staff" | "learners">("staff");
  const users = useResource<StaffUser[]>(() => api("/users"));
  const students = useResource<StudentRecord[]>(() => api("/students"));
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);

  async function createStaff(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api("/users", {
        method: "POST",
        body: {
          full_name: String(form.get("full_name") ?? ""),
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
          role: String(form.get("role") ?? "teacher"),
          preferred_language: String(form.get("preferred_language") ?? "en"),
        },
      });
      toast.success("Account created");
      setOpen(false);
      users.reload();
    } catch (err) {
      toast.error("Could not create the account", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="People"
        description="Staff and learner accounts in your school."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Add staff
          </Button>
        }
      />

      <div className="mb-5 flex gap-2">
        <Button variant={tab === "staff" ? "primary" : "secondary"} size="sm" onClick={() => setTab("staff")}>
          <UserCog className="h-4 w-4" aria-hidden /> Staff ({users.data?.length ?? 0})
        </Button>
        <Button variant={tab === "learners" ? "primary" : "secondary"} size="sm" onClick={() => setTab("learners")}>
          <Users className="h-4 w-4" aria-hidden /> Learners ({students.data?.length ?? 0})
        </Button>
      </div>

      {tab === "staff" ? (
        users.loading ? (
          <Card><LoadingBlock label="Loading staff" /></Card>
        ) : users.error ? (
          <ErrorState message={users.error} onRetry={users.reload} />
        ) : (
          <Card>
            <TableWrap>
              <thead>
                <tr>
                  <Th>Name</Th>
                  <Th>Email</Th>
                  <Th>Role</Th>
                  <Th>Language</Th>
                  <Th>Status</Th>
                </tr>
              </thead>
              <tbody>
                {(users.data ?? []).map((user) => (
                  <tr key={user.id}>
                    <Td className="font-medium">{user.full_name}</Td>
                    <Td>{user.email}</Td>
                    <Td><Badge tone="brand">{user.membership_role ?? user.role}</Badge></Td>
                    <Td>{user.preferred_language.toUpperCase()}</Td>
                    <Td>{user.is_active ? <Badge tone="success">active</Badge> : <Badge>inactive</Badge>}</Td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          </Card>
        )
      ) : students.loading ? (
        <Card><LoadingBlock label="Loading learners" /></Card>
      ) : students.data && students.data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState title="No learners yet" description="Teachers add learners from the Learners page." />
          </CardBody>
        </Card>
      ) : (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Learner</Th>
                <Th>Grade</Th>
                <Th>Language</Th>
                <Th>Consent</Th>
                <Th>Guardian</Th>
              </tr>
            </thead>
            <tbody>
              {(students.data ?? []).map((student) => (
                <tr key={student.id}>
                  <Td className="font-medium">{student.display_name}</Td>
                  <Td>{student.grade_level}</Td>
                  <Td>{student.preferred_language.toUpperCase()}</Td>
                  <Td>{student.consent_verified ? <Badge tone="success">verified</Badge> : <Badge tone="warning">pending</Badge>}</Td>
                  <Td className="text-xs text-muted">{student.guardian_email ?? "—"}</Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="Add a staff account" description="Teachers can create lessons and assign them to classes.">
          <form onSubmit={createStaff} className="space-y-4">
            <Field label="Full name" htmlFor="staff-name" required>
              <Input id="staff-name" name="full_name" required />
            </Field>
            <Field label="Email" htmlFor="staff-email" required>
              <Input id="staff-email" name="email" type="email" required />
            </Field>
            <Field label="Temporary password" htmlFor="staff-password" required hint="At least 10 characters.">
              <Input id="staff-password" name="password" type="password" minLength={10} required />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Role" htmlFor="staff-role">
                <Select id="staff-role" name="role" defaultValue="teacher">
                  <option value="teacher">Teacher</option>
                  <option value="school_admin">School administrator</option>
                </Select>
              </Field>
              <Field label="Language" htmlFor="staff-language">
                <Select id="staff-language" name="preferred_language" defaultValue="en">
                  <option value="en">English</option>
                  <option value="yo">Yorùbá</option>
                  <option value="ha">Hausa</option>
                  <option value="ig">Igbo</option>
                  <option value="fr">Français</option>
                </Select>
              </Field>
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                Create account
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
