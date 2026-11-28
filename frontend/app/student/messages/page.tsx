"use client";

import { ChatWorkspace } from "@/components/chat-workspace";
import { PageHeader } from "@/components/ui";

export default function StudentMessagesPage() {
  return (
    <>
      <PageHeader
        title="Messages"
        description="Your class conversation and any private messages from your teacher. Nothing is shared outside your school."
      />
      <ChatWorkspace mode="student" />
    </>
  );
}
