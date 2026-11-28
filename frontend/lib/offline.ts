"use client";

/**
 * Offline storage and synchronisation.
 *
 * Lessons downloaded by a learner live in IndexedDB. Submissions made while
 * offline are queued and only reported as "synced" after the server confirms
 * them - the UI never claims delivery that has not happened.
 */

import { openDB, type DBSchema, type IDBPDatabase } from "idb";

import { api } from "@/lib/api";
import type { OfflineBundle } from "@/lib/types";

const DB_NAME = "athena-offline";
const DB_VERSION = 1;

interface PendingSubmission {
  clientId: string;
  assessmentId: string;
  answers: Record<string, string | string[] | null>;
  languageCode: string;
  inputMode: string;
  createdAt: string;
  attempts: number;
  lastError?: string;
}

interface AthenaDB extends DBSchema {
  lessons: {
    key: string;
    value: {
      lessonId: string;
      savedAt: string;
      bundle: OfflineBundle;
    };
  };
  submissions: {
    key: string;
    value: PendingSubmission;
    indexes: { "by-created": string };
  };
  meta: { key: string; value: { key: string; value: string } };
}

let dbPromise: Promise<IDBPDatabase<AthenaDB>> | null = null;

function db() {
  if (typeof window === "undefined") {
    throw new Error("Offline storage is only available in the browser");
  }
  if (!dbPromise) {
    dbPromise = openDB<AthenaDB>(DB_NAME, DB_VERSION, {
      upgrade(database) {
        if (!database.objectStoreNames.contains("lessons")) {
          database.createObjectStore("lessons", { keyPath: "lessonId" });
        }
        if (!database.objectStoreNames.contains("submissions")) {
          const store = database.createObjectStore("submissions", { keyPath: "clientId" });
          store.createIndex("by-created", "createdAt");
        }
        if (!database.objectStoreNames.contains("meta")) {
          database.createObjectStore("meta", { keyPath: "key" });
        }
      },
    });
  }
  return dbPromise;
}

export async function saveBundle(bundle: OfflineBundle) {
  const database = await db();
  await database.put("lessons", {
    lessonId: bundle.lesson.lesson_id,
    savedAt: new Date().toISOString(),
    bundle,
  });
}

export async function listSavedLessons() {
  const database = await db();
  const rows = await database.getAll("lessons");
  return rows.sort((a, b) => b.savedAt.localeCompare(a.savedAt));
}

export async function getSavedLesson(lessonId: string) {
  const database = await db();
  return database.get("lessons", lessonId);
}

export async function removeSavedLesson(lessonId: string) {
  const database = await db();
  await database.delete("lessons", lessonId);
}

export async function downloadBundle(lessonId: string, language?: string) {
  const bundle = await api<OfflineBundle>(
    `/lessons/${lessonId}/offline-bundle${language ? `?language=${encodeURIComponent(language)}` : ""}`,
  );
  await saveBundle(bundle);
  return bundle;
}

export async function queueSubmission(input: {
  assessmentId: string;
  answers: Record<string, string | string[] | null>;
  languageCode: string;
  inputMode: string;
}) {
  const database = await db();
  const clientId =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `offline-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  await database.put("submissions", {
    clientId,
    assessmentId: input.assessmentId,
    answers: input.answers,
    languageCode: input.languageCode,
    inputMode: input.inputMode,
    createdAt: new Date().toISOString(),
    attempts: 0,
  });
  return clientId;
}

export async function listPendingSubmissions() {
  const database = await db();
  return database.getAll("submissions");
}

export async function pendingCount() {
  const database = await db();
  return database.count("submissions");
}

/**
 * Push queued submissions. Each one carries a client id so the server can
 * de-duplicate retries; only a server acknowledgement removes it locally.
 */
export async function syncPendingSubmissions(): Promise<{
  synced: number;
  failed: number;
  conflicts: string[];
}> {
  if (typeof navigator !== "undefined" && !navigator.onLine) {
    return { synced: 0, failed: 0, conflicts: [] };
  }
  const database = await db();
  const items = await database.getAll("submissions");
  let synced = 0;
  let failed = 0;
  const conflicts: string[] = [];

  for (const item of items) {
    try {
      await api(`/assessments/${item.assessmentId}/submissions`, {
        method: "POST",
        body: {
          answers: item.answers,
          language_code: item.languageCode,
          input_mode: item.inputMode,
          client_submission_id: item.clientId,
          offline_created_at: item.createdAt,
          accessibility_snapshot: { assessment_id: item.assessmentId, offline: true },
        },
      });
      await database.delete("submissions", item.clientId);
      synced += 1;
    } catch (error) {
      const message = error instanceof Error ? error.message : "Sync failed";
      if (message.toLowerCase().includes("already")) {
        await database.delete("submissions", item.clientId);
        conflicts.push(item.clientId);
        synced += 1;
        continue;
      }
      failed += 1;
      await database.put("submissions", {
        ...item,
        attempts: item.attempts + 1,
        lastError: message,
      });
    }
  }
  return { synced, failed, conflicts };
}

export async function cacheMeta(key: string, value: string) {
  const database = await db();
  await database.put("meta", { key, value });
}

export async function readMeta(key: string) {
  const database = await db();
  const row = await database.get("meta", key);
  return row?.value ?? null;
}
