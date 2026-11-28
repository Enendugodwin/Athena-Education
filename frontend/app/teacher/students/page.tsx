"use client";

import { Plus, Users } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, Button, Card, CardBody, Dialog, DialogContent, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader, Progress, Select, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { ClassRoom, MasteryRecord, StudentRecord } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { GRADE_LEVELS, percent } from "@/lib/utils";

export default function TeacherStudentsPage() {
  const toast = useToast();
  const students = useResource<StudentRecord[]>(() => api("/students"));
  const classes = useResource<ClassRoom[]>(() => api("/classes"));
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [selected, setSelected] = React.useState<StudentRecord | null>(null);
  const mastery = useResource<{ records: MasteryRecord[]; recommendations: unknown[] }>(
    () => api(`/students/${selected?.id}/mastery`),
    [selected?.id],
    { enabled: Boolean(selected) },
  );

  async function createStudent(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api("/students", {
        method: "POST",
        body: {
          full_name: String(form.get("full_name") ?? ""),
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
          grade_level: String(form.get("grade_level") ?? "JSS 2"),
          preferred_language: String(form.get("preferred_language") ?? "en"),
          guardian_email: String(form.get("guardian_email") ?? "") || null,
          class_id: String(form.get("class_id") ?? "") || null,
          consent_granted: form.get("consent_granted") === "on",
        },
      });
      toast.success("Learner account created");
      setOpen(false);
      students.reload();
    } catch (err) {
      toast.error("Could not create the learner", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Learners"
        description="Every learner has their own accessibility profile. You never see a diagnosis here — only the support they need."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Add learner
          </Button>
        }
      />

      {students.loading ? <Card><LoadingBlock label="Loading learners" /></Card> : null}
      {students.error ? <ErrorState message={students.error} onRetry={students.reload} /> : null}

      {students.data && students.data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<Users className="h-8 w-8" aria-hidden />}
              title="No learners yet"
              description="Add a learner account so they can sign in and start learning."
            />
          </CardBody>
        </Card>
      ) : null}

      {students.data && students.data.length > 0 ? (
        <Card>
          <TableWrap>
            <thead>
              <tr>
                <Th>Learner</Th>
                <Th>Grade</Th>
                <Th>Language</Th>
                <Th>Consent</Th>
                <Th>Status</Th>
                <Th>Progress</Th>
              </tr>
            </thead>
            <tbody>
              {students.data.map((student) => (
                <tr key={student.id}>
                  <Td>
                    <button
                      type="button"
                      className="font-medium text-brand-700 underline"
                      onClick={() => setSelected(student)}
                    >
                      {student.display_name}
                    </button>
                    <p className="text-xs text-muted">{student.email}</p>
                  </Td>
                  <Td>{student.grade_level}</Td>
                  <Td>{student.preferred_language.toUpperCase()}</Td>
                  <Td>
                    {student.consent_verified ? (
                      <Badge tone="success">verified</Badge>
                    ) : (
                      <Badge tone="warning">pending</Badge>
                    )}
                  </Td>
                  <Td>{student.is_active ? <Badge tone="success">active</Badge> : <Badge>inactive</Badge>}</Td>
                  <Td>
                    <Link href={`/teacher/performance?student=${student.id}`} className="text-xs underline">
                      View performance
                    </Link>
                  </Td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        </Card>
      ) : null}

      <Dialog open={Boolean(selected)} onOpenChange={(value) => !value && setSelected(null)}>
        <DialogContent
          title={selected ? `${selected.display_name} — mastery` : "Mastery"}
          description="Topic scores come from submitted assessments. Thresholds: 40% and 70%."
          wide
        >
          {mastery.loading ? <p className="text-sm text-muted">Loading…</p> : null}
          {mastery.data ? (
            mastery.data.records.length === 0 ? (
              <p className="text-sm text-muted">No assessment results yet.</p>
            ) : (
              <ul className="space-y-4">
                {mastery.data.records.map((record) => (
                  <li key={`${record.subject}-${record.topic}`}>
                    <div className="mb-1 flex items-center justify-between text-sm">
                      <span className="font-medium">{record.topic}</span>
                      <span className="text-muted">
                        {percent(record.mastery_score)} · {record.level}
                      </span>
                    </div>
                    <Progress
                      value={record.mastery_score * 100}
                      tone={record.level === "foundational" ? "warning" : record.level === "advanced" ? "success" : "brand"}
                    />
                  </li>
                ))}
              </ul>
            )
          ) : null}
          {selected ? (
            <div className="mt-5 flex flex-wrap gap-2">
              <Link href={`/teacher/lessons?student=${selected.id}`} className="text-sm font-medium text-brand-700 underline">
                Assign a lesson
              </Link>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="Add a learner" description="The learner signs in with this email and password." wide>
          <form onSubmit={createStudent} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Full name" htmlFor="student-name" required>
                <Input id="student-name" name="full_name" required />
              </Field>
              <Field label="Display name" htmlFor="student-email" required>
                <Input id="student-email" name="email" type="email" required placeholder="learner@school.org" />
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Temporary password" htmlFor="student-password" required hint="At least 10 characters.">
                <Input id="student-password" name="password" type="password" minLength={10} required />
              </Field>
              <Field label="Guardian email" htmlFor="student-guardian">
                <Input id="student-guardian" name="guardian_email" type="email" />
              </Field>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Grade level" htmlFor="student-grade">
                <Select id="student-grade" name="grade_level" defaultValue="JSS 2">
                  {GRADE_LEVELS.map((grade) => (
                    <option key={grade} value={grade}>
                      {grade}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Preferred language" htmlFor="student-language">
                <Select id="student-language" name="preferred_language" defaultValue="en">
                  <option value="en">English</option>
                  <option value="yo">Yorùbá</option>
                  <option value="ha">Hausa</option>
                  <option value="ig">Igbo</option>
                  <option value="pcm">Nigerian Pidgin</option>
                  <option value="fr">Français</option>
                  <option value="sw">Kiswahili</option>
                  <option value="ar">العربية</option>
                </Select>
              </Field>
            </div>
            <Field label="Class" htmlFor="student-class">
              <Select id="student-class" name="class_id" defaultValue="">
                <option value="">No class yet</option>
                {(classes.data ?? []).map((klass) => (
                  <option key={klass.id} value={klass.id}>
                    {klass.name}
                  </option>
                ))}
              </Select>
            </Field>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" name="consent_granted" className="mt-1" defaultChecked />
              <span>
                Guardian consent for data processing has been recorded. You can add the consent
                record from the learner&apos;s profile afterwards.
              </span>
            </label>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                Create learner
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}
