import { describe, expect, it } from "vitest";

import {
  cn,
  dateLabel,
  initials,
  percent,
  relativeTime,
  severityTone,
  statusTone,
} from "@/lib/utils";

describe("cn", () => {
  it("merges conflicting tailwind classes", () => {
    expect(cn("px-2", "px-4")).toBe("px-4");
    expect(cn("text-sm", false && "hidden", "font-bold")).toBe("text-sm font-bold");
  });
});

describe("percent", () => {
  it("formats fractions as percentages", () => {
    expect(percent(0.5)).toBe("50%");
    expect(percent(0.3333, 1)).toBe("33.3%");
  });

  it("returns a dash for missing values rather than a fake zero", () => {
    expect(percent(null)).toBe("—");
    expect(percent(undefined)).toBe("—");
  });
});

describe("initials", () => {
  it("takes the first letter of the first two names", () => {
    expect(initials("Ngozi Adeyemi")).toBe("NA");
    expect(initials("Tunde")).toBe("T");
  });
});

describe("dateLabel", () => {
  it("handles null and invalid input honestly", () => {
    expect(dateLabel(null)).toBe("—");
    expect(dateLabel("not-a-date")).toBe("not-a-date");
  });

  it("formats a valid ISO date", () => {
    expect(dateLabel("2026-11-28T10:00:00Z")).toMatch(/2026/);
  });
});

describe("relativeTime", () => {
  it("describes recent timestamps", () => {
    expect(relativeTime(new Date().toISOString())).toMatch(/just now|min ago/);
  });
});

describe("statusTone", () => {
  it("maps published and approved states to success", () => {
    expect(statusTone("published")).toBe("success");
    expect(statusTone("approved")).toBe("success");
  });

  it("maps failure states to danger", () => {
    expect(statusTone("failed")).toBe("danger");
    expect(statusTone("rejected")).toBe("danger");
  });

  it("treats review states as informational, never as success", () => {
    expect(statusTone("needs_review")).toBe("info");
    expect(statusTone("machine_translated")).toBe("neutral");
  });
});

describe("severityTone", () => {
  it("reflects declared support levels", () => {
    expect(severityTone("level_3")).toBe("success");
    expect(severityTone("level_1")).toBe("warning");
    expect(severityTone("none")).toBe("neutral");
  });
});
