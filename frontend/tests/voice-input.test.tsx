import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { VoiceInputButton } from "@/components/voice-input-button";

describe("VoiceInputButton", () => {
  it("only starts on a user click and appends a transcript", () => {
    let recognition: FakeRecognition | undefined;
    class FakeRecognition {
      lang = "";
      interimResults = false;
      continuous = false;
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: { error?: string }) => void) | null = null;
      onend: (() => void) | null = null;
      start = vi.fn();
      stop = vi.fn();
      constructor() { recognition = this; }
    }
    Object.defineProperty(window, "SpeechRecognition", { value: FakeRecognition, configurable: true });
    const onTranscript = vi.fn();
    render(<VoiceInputButton language="en-NG" onTranscript={onTranscript} />);

    const button = screen.getByRole("button", { name: "Use voice input" });
    fireEvent.click(button);
    expect(recognition?.start).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Stop voice input" })).toHaveAttribute("aria-pressed", "true");

    act(() => recognition?.onresult?.({ results: [[{ transcript: "Good morning" }]] } as never));
    expect(onTranscript).toHaveBeenCalledWith("Good morning");
    expect(screen.getByRole("status")).toHaveTextContent("Review them before submitting");
  });
});
