"use client";

import { ChatWorkspace, NewConversationButton } from "@/components/chat-workspace";
import { PageHeader } from "@/components/ui";

export default function TeacherMessagesPage() {
  return (
    <>
      <PageHeader
        title="Messages"
        description="One room per class, plus a private conversation with each learner you teach."
        actions={<NewConversationButton />}
      />
      <ChatWorkspace mode="teacher" />
    </>
  );
}
