"use client";

import { GraduationCap, Plus, Users } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, Dialog, DialogContent, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { ClassRoom, StudentRecord } from "@/lib/types";
import { useResource } from "@/lib/useResource";
import { GRADE_LEVELS } from "@/lib/utils";

export function ClassesManager() {
  const toast = useToast();
  const classes = useResource<ClassRoom[]>(() => api("/classes"));
  const students = useResource<StudentRecord[]>(() => api("/students"));
  const [open, setOpen] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const [expanded, setExpanded] = React.useState<string | null>(null);
  const [roster, setRoster] = React.useState<StudentRecord[]>([]);

  async function createClass(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    try {
      await api("/classes", {
        method: "POST",
        body: {
          name: String(form.get("name") ?? ""),
          grade_level: String(form.get("grade_level") ?? "JSS 2"),
          subject_focus: String(form.get("subject_focus") ?? "") || null,
          academic_year: String(form.get("academic_year") ?? "") || null,
        },
      });
      toast.success("Class created");
      setOpen(false);
      classes.reload();
    } catch (err) {
      toast.error("Could not create the class", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  async function loadRoster(classId: string) {
    if (expanded === classId) {
      setExpanded(null);
      return;
    }
    setExpanded(classId);
    try {
      setRoster(await api<StudentRecord[]>(`/classes/${classId}/students`));
    } catch {
      setRoster([]);
    }
  }

  async function enroll(classId: string, studentId: string) {
    try {
      await api(`/classes/${classId}/enrollments`, { method: "POST", body: { student_id: studentId } });
      toast.success("Learner enrolled");
      await loadRoster(classId);
      classes.reload();
    } catch (err) {
      toast.error("Could not enrol", err instanceof Error ? err.message : undefined);
    }
  }

  return (
    <>
      <PageHeader
        title="Classes"
        description="Group learners so a lesson can be assigned once."
        actions={
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden /> New class
          </Button>
        }
      />

      {classes.loading ? <Card><LoadingBlock label="Loading classes" /></Card> : null}
      {classes.error ? <ErrorState message={classes.error} onRetry={classes.reload} /> : null}

      {classes.data && classes.data.length === 0 ? (
        <Card>
          <CardBody>
            <EmptyState
              icon={<GraduationCap className="h-8 w-8" aria-hidden />}
              title="No classes yet"
              description="Create a class, then enrol learners from your school."
            />
          </CardBody>
        </Card>
      ) : null}

      <div className="grid gap-4 md:grid-cols-2">
        {(classes.data ?? []).map((klass) => {
          const count = students.data?.length ?? 0;
          return (
            <Card key={klass.id}>
              <CardHeader
                title={klass.name}
                description={`${klass.grade_level}${klass.subject_focus ? ` Â· ${klass.subject_focus}` : ""}`}
                action={<Badge tone="brand">join code {klass.join_code}</Badge>}
              />
              <CardBody className="space-y-3">
                <p className="flex items-center gap-2 text-sm text-muted">
                  <Users className="h-4 w-4" aria-hidden />
                  {klass.student_count ?? 0} enrolled Â· capacity {klass.capacity}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" size="sm" onClick={() => void loadRoster(klass.id)}>
                    {expanded === klass.id ? "Hide learners" : "Manage learners"}
                  </Button>
                  <Link
                    href={`/teacher/lessons?class=${klass.id}`}
                    className="inline-flex h-8 items-center rounded-lg border border-line px-3 text-sm font-medium"
                  >
                    Assign a lesson
                  </Link>
                </div>

                {expanded === klass.id ? (
                  <div className="rounded-lg border border-line p-3">
                    {roster.length === 0 ? (
                      <p className="text-xs text-muted">No learners enrolled yet.</p>
                    ) : (
                      <ul className="divide-y divide-line text-sm">
                        {roster.map((student) => (
                          <li key={student.id} className="py-1.5">{student.display_name}</li>
                        ))}
                      </ul>
                    )}
                    <div className="mt-3">
                      <label htmlFor={`enrol-${klass.id}`} className="mb-1 block text-xs font-medium">
                        Enrol a learner
                      </label>
                      <select
                        id={`enrol-${klass.id}`}
                        className="h-9 w-full rounded-lg border border-line px-2 text-sm"
                        defaultValue=""
                        onChange={(event) => {
                          if (event.target.value) void enroll(klass.id, event.target.value);
                          event.target.value = "";
                        }}
                      >
                        <option value="">Choose a learnerâ€¦</option>
                        {(students.data ?? [])
                          .filter((student) => !roster.some((row) => row.id === student.id))
                          .map((student) => (
                            <option key={student.id} value={student.id}>
                              {student.display_name} ({student.grade_level})
                            </option>
                          ))}
                      </select>
                      <p className="mt-1 text-xs text-muted">
                        {count} learner(s) in the school.
                      </p>
                    </div>
                  </div>
                ) : null}
              </CardBody>
            </Card>
          );
        })}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent title="Create a class" description="You can change these details later.">
          <form onSubmit={createClass} className="space-y-4">
            <Field label="Class name" htmlFor="class-name" required>
              <Input id="class-name" name="name" required placeholder="JSS 2 Science" />
            </Field>
            <Field label="Grade level" htmlFor="class-grade" required>
              <select
                id="class-grade"
                name="grade_level"
                className="h-10 w-full rounded-lg border border-line px-3 text-sm"
                defaultValue="JSS 2"
              >
                {GRADE_LEVELS.map((grade) => (
                  <option key={grade} value={grade}>
                    {grade}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Subject focus" htmlFor="class-subject">
              <Input id="class-subject" name="subject_focus" placeholder="Science" />
            </Field>
            <Field label="Academic year" htmlFor="class-year">
              <Input id="class-year" name="academic_year" placeholder="2026/2027" />
            </Field>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" loading={busy}>
                Create class
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </>
  );
}

