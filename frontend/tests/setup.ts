import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

// jsdom has no speech synthesis; components must degrade gracefully.
Object.defineProperty(window, "speechSynthesis", {
  value: undefined,
  writable: true,
});
