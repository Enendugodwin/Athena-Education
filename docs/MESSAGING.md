# Messaging (chat rooms)

## Room types

| Type | Members | Created by | Purpose |
| --- | --- | --- | --- |
| `class` | the class teacher(s) + every enrolled learner | teacher or admin, `POST /chat/rooms/class/{class_id}` | one place for the whole class |
| `direct` | exactly one teacher + one learner | teacher, `POST /chat/rooms/direct` | private follow-up (a re-teach, a concern) |

One room per class, enforced by `UNIQUE(class_id)`. One direct room per
teacher/learner pair, enforced by `UNIQUE(teacher_id, student_id)`, so reopening a
conversation always returns the existing one instead of fragmenting the history.

## Safety boundary

This is a school product, so the boundary is deliberately narrow:

- **No learner-to-learner channel.** There is no room type that can contain two
  learners, so the API cannot be coaxed into creating one.
- **A room with a learner always has a teacher.** `direct` rooms require a
  `teacher_id` and a `student_id`; `class` rooms require a class.
- **A teacher can only message learners they teach.** Opening a direct room checks
  that the learner is enrolled in one of that teacher's classes — otherwise `403`.
- **Nothing leaves the school.** Every room and message carries `school_id` and is
  protected by its own RLS policy, so a message cannot be read across tenants even
  with a valid id.
- **Moderation is retained.** Removing a message is a soft delete (`deleted_at`,
  `deleted_by`); the row stays for safeguarding review and the UI shows
  "[message removed]". Teachers and administrators can remove anything in their
  school; a learner can remove only their own message, within 15 minutes.
- **No attachments in the MVP.** Files would need moderation and malware scanning
  on a channel children use; lesson materials already have a reviewed upload path.

## API

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/chat/rooms` | Rooms visible to the caller, newest activity first |
| POST | `/chat/rooms/class/{class_id}` | Idempotent |
| POST | `/chat/rooms/direct` | `{student_id}`, idempotent |
| GET | `/chat/rooms/{id}` | One room with its last message |
| GET | `/chat/rooms/{id}/messages?after={message_id}&limit=50` | Cursor-based polling |
| POST | `/chat/rooms/{id}/messages` | `{body}` — 1–2000 characters |
| DELETE | `/chat/messages/{id}` | Soft removal, audited |

## Why polling and not a socket

Chat is the only part of ATHENA where a 5-second poll is the right engineering
choice: school networks drop long-lived connections, a PWA may be resumed from
background, and the volume is tiny. The client polls with the id of the last
message it has, so a response is a delta, not the whole thread. If the poll fails
the UI keeps what it has and tries again — it never claims a message was delivered
when it was not.

## Data model

```
chat_rooms (id, school_id, kind, title, class_id, teacher_id, student_id,
            is_archived, last_message_at)
chat_messages (id, school_id, room_id, sender_id, sender_role, body,
              language_code, deleted_at, deleted_by, created_at)
```

`last_message_at` is denormalised so the room list can be ordered without scanning
messages, and `ix_chat_messages_room_created` keeps the polling query cheap.

## Interfaces

- `/teacher/messages` — conversations list, class and direct rooms, composer, plus
  "open class room" and "start a conversation" controls.
- `/student/messages` — the learner's class room and any private conversation. The
  learner UI contains no learner picker and no way to start a conversation.

Both show sender name and role on every message, so a learner always knows whether
they are reading a teacher or a classmate.
