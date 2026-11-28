import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

export function percent(value: number | null | undefined, digits = 0) {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(date);
}

export function dateTimeLabel(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export function relativeTime(value: string | null | undefined) {
  if (!value) return "";
  const date = new Date(value);
  const diff = Date.now() - date.getTime();
  const minutes = Math.round(diff / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  return `${days} d ago`;
}

export const SUBJECT_SUGGESTIONS = [
  "Science",
  "Mathematics",
  "English",
  "Social Studies",
  "Biology",
  "Physics",
  "Chemistry",
  "Geography",
  "History",
  "Computer Science",
];

export const GRADE_LEVELS = ["Primary 1", "Primary 2", "Primary 3", "Primary 4", "Primary 5", "Primary 6", "JSS 1", "JSS 2", "JSS 3", "SS 1", "SS 2", "SS 3"];

export function severityTone(level: string) {
  switch (level) {
    case "level_3":
      return "success" as const;
    case "level_2":
      return "info" as const;
    case "level_1":
      return "warning" as const;
    default:
      return "neutral" as const;
  }
}

export function statusTone(status: string) {
  switch (status) {
    case "published":
    case "approved":
    case "completed":
    case "succeeded":
    case "graded":
      return "success" as const;
    case "needs_review":
    case "in_review":
    case "queued":
    case "requested":
    case "recommended":
    case "in_transit":
    case "running":
      return "info" as const;
    case "failed":
    case "rejected":
    case "conflict":
      return "danger" as const;
    case "draft":
    case "machine_translated":
      return "neutral" as const;
    default:
      return "neutral" as const;
  }
}
