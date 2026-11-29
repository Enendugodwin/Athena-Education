"use client";

import { Mic, MicOff } from "lucide-react";
import * as React from "react";

import { Button } from "@/components/ui";

type RecognitionAlternative = { transcript: string };
type RecognitionResult = ArrayLike<RecognitionAlternative> & { isFinal: boolean };
type RecognitionEvent = { results: ArrayLike<RecognitionResult> };
type RecognitionLike = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: RecognitionEvent) => void) | null;
  onerror: ((event: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
type RecognitionConstructor = new () => RecognitionLike;

export function VoiceInputButton({
  onTranscript,
  language,
  disabled = false,
}: {
  onTranscript: (text: string) => void;
  language: string;
  disabled?: boolean;
}) {
  const [supported, setSupported] = React.useState(false);
  const [listening, setListening] = React.useState(false);
  const [message, setMessage] = React.useState("");
  const recognition = React.useRef<RecognitionLike | null>(null);

  React.useEffect(() => {
    const host = window as Window & {
      SpeechRecognition?: RecognitionConstructor;
      webkitSpeechRecognition?: RecognitionConstructor;
    };
    setSupported(Boolean(host.SpeechRecognition ?? host.webkitSpeechRecognition));
    return () => recognition.current?.stop();
  }, []);

  function toggle() {
    if (listening) {
      recognition.current?.stop();
      setListening(false);
      setMessage("Voice input stopped.");
      return;
    }
    const host = window as Window & {
      SpeechRecognition?: RecognitionConstructor;
      webkitSpeechRecognition?: RecognitionConstructor;
    };
    const Constructor = host.SpeechRecognition ?? host.webkitSpeechRecognition;
    if (!Constructor) {
      setMessage("Voice input is not supported in this browser. You can type or use your symbol board.");
      return;
    }
    try {
      const instance = new Constructor();
      instance.lang = language || "en";
      instance.interimResults = false;
      instance.continuous = false;
      instance.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript?.trim();
        if (transcript) {
          onTranscript(transcript);
          setMessage("Words added. Review them before submitting.");
        }
      };
      instance.onerror = (event) => {
        setListening(false);
        setMessage(
          event.error === "not-allowed"
            ? "Microphone access was not allowed. You can keep typing or use AAC."
            : "Voice input stopped. You can keep typing or use AAC.",
        );
      };
      instance.onend = () => setListening(false);
      recognition.current = instance;
      setMessage("Listening. ATHENA receives only the text you submit; your browser may use its own speech service.");
      setListening(true);
      instance.start();
    } catch {
      setListening(false);
      setMessage("Could not start voice input. You can keep typing or use AAC.");
    }
  }

  return (
    <div className="inline-flex flex-col items-start gap-1">
      <Button
        type="button"
        variant="secondary"
        size="sm"
        disabled={disabled}
        aria-pressed={listening}
        onClick={toggle}
      >
        {listening ? <MicOff className="h-4 w-4" aria-hidden /> : <Mic className="h-4 w-4" aria-hidden />}
        {listening ? "Stop voice input" : "Use voice input"}
      </Button>
      <span role="status" aria-live="polite" className="text-xs text-muted">
        {message || (supported ? "Optional; review the transcript before sending." : "Optional voice input; typing and AAC remain available.")}
      </span>
    </div>
  );
}
