"use client";

import { CalendarCheck, Check, Users } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, Stat, TableWrap, Td, Th } from "@/components/ui";
import { api } from "@/lib/api";
import { useToast } from "@/lib/toast";
import type { ClassRoom } from "@/lib/types";
import { useResource } from "@/lib/useResource";

type Mark = "present" | "late" | "absent" | "excused";
type MarkInput = Mark | "not_recorded" | "";
interface RosterRow {
  student_id: string;
  display_name: string;
  status: Mark | null;
  note: string | null;
  last_active_at: string | null;
  active_minutes_7d: number;
  submissions_7d: number;
}
interface RosterPayload {
  class_id: string;
  class_name: string;
  date: string;
  students: RosterRow[];
}
interface SummaryPayload {
  classes: number;
  enrolled: number;
  marked: number;
  unmarked: number;
  counts: Record<Mark, number>;
}

function localDay() {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export default function TeacherAttendancePage() {
  const toast = useToast();
  const [day, setDay] = React.useState(localDay);
  const [classId, setClassId] = React.useState("");
  const [marks, setMarks] = React.useState<Record<string, MarkInput>>({});
  const [saving, setSaving] = React.useState(false);
  const classes = useResource<ClassRoom[]>(() => api("/classes"));

  React.useEffect(() => {
    if (!classId && classes.data?.length) setClassId(classes.data[0].id);
  }, [classId, classes.data]);

  const roster = useResource<RosterPayload | null>(
    () => classId ? api(`/attendance/classes/${classId}?day=${day}`) : Promise.resolve(null),
    [classId, day],
  );
  const summary = useResource<SummaryPayload>(
    () => api(`/attendance/summary?day=${day}`),
    [day],
  );

  React.useEffect(() => {
    if (!roster.data) return;
    setMarks(Object.fromEntries(roster.data.students.map((row) => [row.student_id, row.status ?? ""])));
  }, [roster.data]);

  const selectedMarks = Object.values(marks).filter((value): value is Mark => ["present", "late", "absent", "excused"].includes(value));
  const totals = selectedMarks.reduce<Record<Mark, number>>(
    (counts, value) => ({ ...counts, [value]: counts[value] + 1 }),
    { present: 0, late: 0, absent: 0, excused: 0 },
  );

  async function saveRegister() {
    if (!roster.data) return;
    const entries = roster.data.students
      .filter((row) => marks[row.student_id])
      .map((row) => ({ student_id: row.student_id, status: marks[row.student_id] }));
    if (!entries.length) return;
    setSaving(true);
    try {
      const saved = await api<RosterPayload>(`/attendance/classes/${classId}`, {
        method: "PUT",
        body: { attendance_date: day, entries },
      });
      roster.reload();
      summary.reload();
      toast.success("Attendance saved", `${entries.length} learner record(s) updated.`);
      setMarks(Object.fromEntries(saved.students.map((row) => [row.student_id, row.status ?? ""])));
    } catch (err) {
      toast.error("Attendance was not saved", err instanceof Error ? err.message : undefined);
    } finally {
      setSaving(false);
    }
  }

  function markAll(status: Mark) {
    if (!roster.data) return;
    setMarks(Object.fromEntries(roster.data.students.map((row) => [row.student_id, status])));
  }

  return (
    <>
      <PageHeader
        title="Attendance and class check-in"
        description="Record the roll-call yourself. Unmarked learners stay “not recorded”; ATHENA never infers absence from app activity."
        actions={<Badge tone="info"><CalendarCheck className="mr-1 h-4 w-4" aria-hidden /> Daily register</Badge>}
      />
      <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Present" value={totals.present} />
        <Stat label="Late" value={totals.late} />
        <Stat label="Absent" value={totals.absent} tone={totals.absent ? "warning" : "neutral"} />
        <Stat label="Not recorded" value={roster.data ? roster.data.students.length - selectedMarks.length : summary.data?.unmarked ?? 0} />
      </div>

      <Card>
        <CardHeader title="Class roll-call" description="Recent platform activity is shown separately from attendance." />
        <CardBody className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="attendance-class" className="mb-1 block text-sm font-medium">Class</label>
              <Select id="attendance-class" value={classId} onChange={(event) => setClassId(event.target.value)}>
                {(classes.data ?? []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
              </Select>
            </div>
            <div>
              <label htmlFor="attendance-date" className="mb-1 block text-sm font-medium">Date</label>
              <Input id="attendance-date" type="date" value={day} onChange={(event) => setDay(event.target.value)} />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="secondary" size="sm" onClick={() => markAll("present")} disabled={!roster.data?.students.length}>
              <Check className="h-4 w-4" aria-hidden /> Mark all present
            </Button>
            <Button type="button" size="sm" onClick={() => void saveRegister()} loading={saving} disabled={!selectedMarks.length}>
              Save attendance
            </Button>
            <span className="text-xs text-muted">{summary.data?.marked ?? 0} marked across {summary.data?.classes ?? 0} class(es) today.</span>
          </div>

          {classes.loading || roster.loading ? <LoadingBlock label="Loading class roster" /> : null}
          {classes.error ? <ErrorState message={classes.error} onRetry={classes.reload} /> : null}
          {roster.error ? <ErrorState message={roster.error} onRetry={roster.reload} /> : null}
          {!classes.loading && !classes.error && !classes.data?.length ? (
            <EmptyState icon={<Users className="h-8 w-8" aria-hidden />} title="No classes assigned" description="Once a class is assigned to you, its roll-call will appear here." />
          ) : null}
          {roster.data && !roster.data.students.length ? (
            <EmptyState title="No active learners in this class" description="Enroll learners to start a register." />
          ) : null}
          {roster.data?.students.length ? (
            <TableWrap>
              <thead>
                <tr><Th>Learner</Th><Th>Attendance</Th><Th>Last active</Th><Th>Study time (7d)</Th><Th>Assessments (7d)</Th></tr>
              </thead>
              <tbody>
                {roster.data.students.map((row) => (
                  <tr key={row.student_id}>
                    <Td className="font-medium">{row.display_name}</Td>
                    <Td>
                      <label className="sr-only" htmlFor={`mark-${row.student_id}`}>Attendance for {row.display_name}</label>
                      <Select
                        id={`mark-${row.student_id}`}
                        value={marks[row.student_id] ?? ""}
                        onChange={(event) => setMarks((current) => ({ ...current, [row.student_id]: event.target.value as Mark | "" }))}
                      >
                        <option value="">Not recorded</option>
                        <option value="present">Present</option>
                        <option value="late">Late</option>
                        <option value="absent">Absent</option>
                        <option value="excused">Excused</option>
                        {row.status ? <option value="not_recorded">Clear this mark</option> : null}
                      </Select>
                    </Td>
                    <Td>{row.last_active_at ? new Date(row.last_active_at).toLocaleString() : "No recent activity"}</Td>
                    <Td>{row.active_minutes_7d}</Td>
                    <Td>{row.submissions_7d}</Td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          ) : null}
          <p className="text-xs text-muted">Activity helps you choose who to check in with; it does not establish attendance or imply a learner’s ability.</p>
        </CardBody>
      </Card>
    </>
  );
}
