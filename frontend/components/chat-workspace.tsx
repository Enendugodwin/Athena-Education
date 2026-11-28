"use client";

import { MessageSquare, Send } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, EmptyState, ErrorState, LoadingBlock, Select, Textarea } from "@/components/ui";
import { api } from "@/lib/api";
import { useAccessibility } from "@/lib/a11y";
import { useAuth } from "@/lib/auth";
import { useToast } from "@/lib/toast";
import { useResource } from "@/lib/useResource";
import { cn, dateTimeLabel, relativeTime } from "@/lib/utils";

interface ChatRoom {
  id: string;
  kind: "class" | "direct";
  title: string;
  class_name: string | null;
  teacher_name: string | null;
  student_name: string | null;
  last_message: { preview: string; sender_name: string; at: string } | null;
  last_message_at: string | null;
}

interface ChatMessage {
  id: string;
  sender_id: string;
  sender_name: string;
  sender_role: string;
  body: string;
  translated: boolean;
  original_body: string | null;
  source_language: string;
  available_languages: string[];
  deleted: boolean;
  created_at: string;
}

export function ChatWorkspace({ mode }: { mode: "teacher" | "student" }) {
  const { me } = useAuth();
  const { profile } = useAccessibility();
  const readerLanguage = profile.language_code || "en";
  const toast = useToast();
  const rooms = useResource<ChatRoom[]>(() => api("/chat/rooms"));
  const [activeId, setActiveId] = React.useState<string | null>(null);
  const [messages, setMessages] = React.useState<ChatMessage[]>([]);
  const [cursor, setCursor] = React.useState<string | null>(null);
  const [loadingThread, setLoadingThread] = React.useState(false);
  const [draft, setDraft] = React.useState("");
  const [sending, setSending] = React.useState(false);
  const [threadError, setThreadError] = React.useState<string | null>(null);
  const endRef = React.useRef<HTMLDivElement | null>(null);

  const active = (rooms.data ?? []).find((room) => room.id === activeId) ?? null;

  React.useEffect(() => {
    if (activeId || !rooms.data?.length) return;
    setActiveId(rooms.data[0].id);
  }, [rooms.data, activeId]);

  const loadThread = React.useCallback(
    async (roomId: string, after?: string | null) => {
      const query = `?language=${encodeURIComponent(readerLanguage)}&limit=100${after ? `&after=${after}` : ""}`;
      const body = await api<{ messages: ChatMessage[]; cursor: string | null }>(
        `/chat/rooms/${roomId}/messages${query}`,
      );
      setThreadError(null);
      if (after) {
        setMessages((current) => {
          const seen = new Set(current.map((m) => m.id));
          return [...current, ...body.messages.filter((m) => !seen.has(m.id))];
        });
      } else {
        setMessages(body.messages);
      }
      if (body.messages.length) setCursor(body.messages[body.messages.length - 1].id);
    },
    [],
  );

  React.useEffect(() => {
    if (!activeId) return;
    setLoadingThread(true);
    setMessages([]);
    setCursor(null);
    loadThread(activeId, null)
      .catch((err) => setThreadError(err instanceof Error ? err.message : "Could not load messages"))
      .finally(() => setLoadingThread(false));
  }, [activeId, loadThread]);

  // Poll for new messages. Chat is the one place in ATHENA where a short poll is
  // the right call: it survives flaky school networks and needs no socket.
  React.useEffect(() => {
    if (!activeId) return;
    const timer = window.setInterval(() => {
      loadThread(activeId, cursor).catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [activeId, cursor, loadThread]);

  React.useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || !activeId) return;
    setSending(true);
    try {
      const created = await api<ChatMessage>(`/chat/rooms/${activeId}/messages`, {
        method: "POST",
        body: { body },
      });
      setMessages((current) => [...current, created]);
      setCursor(created.id);
      setDraft("");
      rooms.reload();
    } catch (err) {
      toast.error("Message not sent", err instanceof Error ? err.message : undefined);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)]">
      <Card className="h-fit">
        <CardHeader
          title="Conversations"
          description={mode === "teacher" ? "Your classes and individual learners." : "Your class and your teacher."}
        />
        <CardBody className="max-h-[32rem] space-y-1 overflow-y-auto p-2">
          {rooms.loading ? <LoadingBlock label="Loading conversations" /> : null}
          {rooms.error ? <ErrorState message={rooms.error} onRetry={rooms.reload} /> : null}
          {rooms.data && rooms.data.length === 0 ? (
            <EmptyState
              icon={<MessageSquare className="h-7 w-7" aria-hidden />}
              title="No conversations yet"
              description={
                mode === "teacher"
                  ? "Open a class room or start a conversation with a learner."
                  : "Your teacher will start a conversation with your class."
              }
            />
          ) : null}
          {(rooms.data ?? []).map((room) => (
            <button
              key={room.id}
              type="button"
              onClick={() => setActiveId(room.id)}
              aria-current={room.id === activeId ? "true" : undefined}
              className={cn(
                "w-full rounded-lg border px-3 py-2 text-left",
                room.id === activeId
                  ? "border-brand-200 bg-brand-50"
                  : "border-transparent hover:bg-slate-50",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-medium text-ink">{room.title}</span>
                <Badge tone={room.kind === "class" ? "brand" : "neutral"}>
                  {room.kind === "class" ? "class" : "1:1"}
                </Badge>
              </div>
              <p className="mt-0.5 truncate text-xs text-muted">
                {room.last_message
                  ? `${room.last_message.sender_name}: ${room.last_message.preview}`
                  : "No messages yet"}
              </p>
              {room.last_message_at ? (
                <p className="mt-0.5 text-[0.7rem] text-slate-400">{relativeTime(room.last_message_at)}</p>
              ) : null}
            </button>
          ))}
        </CardBody>
      </Card>

      <Card className="flex min-h-[32rem] flex-col">
        <CardHeader
          title={active?.title ?? "Select a conversation"}
          description={
            active
              ? active.kind === "class"
                ? `Whole class · ${active.teacher_name ?? "teacher"}`
                : `Private · ${active.teacher_name ?? "teacher"} and ${active.student_name ?? "learner"}`
              : "Messages stay inside your school."
          }
          action={active ? <Badge tone="info">updates every 5s</Badge> : undefined}
        />
        <CardBody className="flex-1 overflow-y-auto" >
          {loadingThread ? <LoadingBlock label="Loading messages" /> : null}
          {threadError ? <ErrorState message={threadError} /> : null}
          {!loadingThread && !threadError && messages.length === 0 ? (
            <EmptyState title="No messages yet" description="Say hello to get the conversation started." />
          ) : null}
          <ol className="space-y-3">
            {messages.map((message) => {
              const mine = message.sender_id === me?.user.id;
              return (
                <li key={message.id} className={cn("flex", mine ? "justify-end" : "justify-start")}>
                  <div
                    className={cn(
                      "max-w-[34rem] rounded-lg px-3 py-2 text-sm",
                      mine ? "bg-brand-600 text-white" : "border border-line bg-slate-50 text-ink",
                    )}
                  >
                    <p className={cn("text-[0.7rem] font-semibold uppercase tracking-wide", mine ? "text-brand-100" : "text-muted")}>
                      {message.sender_name} · {message.sender_role.replace("_", " ")}
                    </p>
                    <p className={cn("mt-0.5 whitespace-pre-line", message.deleted && "italic opacity-70")}>
                      {message.body}
                    </p>
                    {message.translated && message.original_body ? (
                      <details className="mt-1">
                        <summary
                          className={cn(
                            "cursor-pointer text-[0.7rem] underline",
                            mine ? "text-brand-100" : "text-brand-700",
                          )}
                        >
                          Translated from {message.source_language.toUpperCase()} · show original
                        </summary>
                        <p className={cn("mt-1 border-l-2 pl-2 text-xs", mine ? "border-brand-300 text-brand-100" : "border-line text-muted")}>
                          {message.original_body}
                        </p>
                      </details>
                    ) : null}
                    <p className={cn("mt-1 text-[0.65rem]", mine ? "text-brand-100" : "text-slate-400")}>
                      {dateTimeLabel(message.created_at)}
                    </p>
                  </div>
                </li>
              );
            })}
          </ol>
          <div ref={endRef} />
        </CardBody>

        <form onSubmit={send} className="border-t border-line px-5 py-4">
          <label htmlFor="chat-draft" className="mb-1 block text-sm font-medium text-ink">
            Message
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Textarea
              id="chat-draft"
              rows={2}
              maxLength={2000}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={active ? "Write a message…" : "Select a conversation first"}
              disabled={!active}
              className="min-h-11 flex-1"
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void send(event as unknown as React.FormEvent);
                }
              }}
            />
            <Button type="submit" loading={sending} disabled={!active || !draft.trim()}>
              <Send className="h-4 w-4" aria-hidden /> Send
            </Button>
          </div>
          <p className="mt-1 text-xs text-muted">
            {draft.length}/2000 characters. Messages are visible to your school and kept for
            safeguarding review.
          </p>
        </form>
      </Card>
    </div>
  );
}

export function NewConversationButton() {
  const toast = useToast();
  const students = useResource<Array<{ id: string; display_name: string; grade_level: string }>>(
    () => api("/students"),
  );
  const classes = useResource<Array<{ id: string; name: string; grade_level: string }>>(() => api("/classes"));
  const [studentId, setStudentId] = React.useState("");
  const [classId, setClassId] = React.useState("");
  const [busy, setBusy] = React.useState(false);

  async function open(target: "student" | "class") {
    setBusy(true);
    try {
      if (target === "student") {
        await api("/chat/rooms/direct", { method: "POST", body: { student_id: studentId } });
        toast.success("Conversation opened");
      } else {
        await api(`/chat/rooms/class/${classId}`, { method: "POST" });
        toast.success("Class room opened");
      }
      window.location.reload();
    } catch (err) {
      toast.error("Could not open the conversation", err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="min-w-48">
        <label htmlFor="chat-class" className="mb-1 block text-xs font-medium text-muted">
          Class room
        </label>
        <Select id="chat-class" value={classId} onChange={(event) => setClassId(event.target.value)}>
          <option value="">Choose a class…</option>
          {(classes.data ?? []).map((klass) => (
            <option key={klass.id} value={klass.id}>
              {klass.name}
            </option>
          ))}
        </Select>
      </div>
      <Button size="sm" variant="secondary" onClick={() => void open("class")} disabled={!classId} loading={busy}>
        Open class room
      </Button>
      <div className="min-w-48">
        <label htmlFor="chat-student" className="mb-1 block text-xs font-medium text-muted">
          Direct with a learner
        </label>
        <Select id="chat-student" value={studentId} onChange={(event) => setStudentId(event.target.value)}>
          <option value="">Choose a learner…</option>
          {(students.data ?? []).map((student) => (
            <option key={student.id} value={student.id}>
              {student.display_name} · {student.grade_level}
            </option>
          ))}
        </Select>
      </div>
      <Button size="sm" onClick={() => void open("student")} disabled={!studentId} loading={busy}>
        Start conversation
      </Button>
    </div>
  );
}

