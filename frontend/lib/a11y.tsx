"use client";

import * as React from "react";

import { api, ApiError } from "@/lib/api";
import type { AacBoard, AccessibilityProfile } from "@/lib/types";

const DEFAULTS: AccessibilityProfile = {
  id: "",
  user_id: "",
  student_id: null,
  display_name: "My settings",
  is_default: true,
  screen_reader_optimized: false,
  high_contrast: false,
  font_scale: 1,
  audio_descriptions: false,
  math_accessible: false,
  captions_enabled: false,
  transcripts_enabled: false,
  caption_size: 1,
  visual_notifications: false,
  sign_language_code: null,
  aac_enabled: false,
  aac_board_id: null,
  text_only_input: false,
  tts_output: false,
  voice_input_enabled: false,
  reduced_motion: false,
  keyboard_navigation: false,
  simplified_language: false,
  extended_time: false,
  preferred_pace: "standard",
  preferred_format: "text",
  language_code: "en",
  extras: {},
  updated_at: "",
};

interface A11yState {
  profile: AccessibilityProfile;
  loading: boolean;
  saving: boolean;
  error: string | null;
  board: AacBoard | null;
  save: (patch: Partial<AccessibilityProfile>) => Promise<void>;
  reload: () => Promise<void>;
  announce: (message: string) => void;
  liveMessage: string;
}

const AccessibilityContext = React.createContext<A11yState | null>(null);

function applyToDocument(profile: AccessibilityProfile) {
  const root = document.documentElement;
  root.style.setProperty("--athena-font-scale", String(profile.font_scale));
  root.style.setProperty("--athena-caption-scale", String(profile.caption_size));
  root.dataset.contrast = profile.high_contrast ? "high" : "normal";
  root.dataset.reducedMotion = profile.reduced_motion ? "true" : "false";
  root.dataset.pace = profile.preferred_pace;
  root.lang = profile.language_code || "en";
}

export function AccessibilityProvider({
  children,
  enabled,
}: {
  children: React.ReactNode;
  enabled: boolean;
}) {
  const [profile, setProfile] = React.useState<AccessibilityProfile>(DEFAULTS);
  const [loading, setLoading] = React.useState(enabled);
  const [saving, setSaving] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [board, setBoard] = React.useState<AacBoard | null>(null);
  const [liveMessage, setLiveMessage] = React.useState("");

  const announce = React.useCallback((message: string) => {
    setLiveMessage("");
    window.setTimeout(() => setLiveMessage(message), 60);
  }, []);

  const reload = React.useCallback(async () => {
    if (!enabled) return;
    try {
      const value = await api<AccessibilityProfile>("/me/accessibility");
      setProfile(value);
      applyToDocument(value);
      if (value.aac_board_id) {
        try {
          setBoard(await api<AacBoard>(`/aac-boards/${value.aac_board_id}`));
        } catch {
          setBoard(null);
        }
      }
    } catch (err) {
      if (!(err instanceof ApiError && err.status === 401)) {
        setError(err instanceof Error ? err.message : "Could not load accessibility settings");
      }
    } finally {
      setLoading(false);
    }
  }, [enabled]);

  React.useEffect(() => {
    void reload();
  }, [reload]);

  // Honour an OS-level reduced-motion preference even before the profile loads.
  React.useEffect(() => {
    applyToDocument(profile);
  }, [profile]);

  const save = React.useCallback(
    async (patch: Partial<AccessibilityProfile>) => {
      setSaving(true);
      setError(null);
      const optimistic = { ...profile, ...patch };
      setProfile(optimistic);
      applyToDocument(optimistic);
      try {
        const payload = {
          display_name: optimistic.display_name,
          screen_reader_optimized: optimistic.screen_reader_optimized,
          high_contrast: optimistic.high_contrast,
          font_scale: optimistic.font_scale,
          audio_descriptions: optimistic.audio_descriptions,
          math_accessible: optimistic.math_accessible,
          captions_enabled: optimistic.captions_enabled,
          transcripts_enabled: optimistic.transcripts_enabled,
          caption_size: optimistic.caption_size,
          visual_notifications: optimistic.visual_notifications,
          sign_language_code: optimistic.sign_language_code,
          aac_enabled: optimistic.aac_enabled,
          aac_board_id: optimistic.aac_board_id,
          text_only_input: optimistic.text_only_input,
          tts_output: optimistic.tts_output,
          voice_input_enabled: optimistic.voice_input_enabled,
          reduced_motion: optimistic.reduced_motion,
          keyboard_navigation: optimistic.keyboard_navigation,
          simplified_language: optimistic.simplified_language,
          extended_time: optimistic.extended_time,
          preferred_pace: optimistic.preferred_pace,
          preferred_format: optimistic.preferred_format,
          language_code: optimistic.language_code,
          extras: optimistic.extras,
        };
        const saved = await api<AccessibilityProfile>("/me/accessibility", {
          method: "PUT",
          body: payload,
        });
        setProfile(saved);
        applyToDocument(saved);
        announce("Accessibility settings saved");
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not save settings");
        announce("Could not save accessibility settings");
      } finally {
        setSaving(false);
      }
    },
    [profile, announce],
  );

  const value = React.useMemo<A11yState>(
    () => ({ profile, loading, saving, error, board, save, reload, announce, liveMessage }),
    [profile, loading, saving, error, board, save, reload, announce, liveMessage],
  );

  return (
    <AccessibilityContext.Provider value={value}>
      {children}
      <div aria-live="polite" aria-atomic="true" className="sr-only">
        {liveMessage}
      </div>
    </AccessibilityContext.Provider>
  );
}

export function useAccessibility() {
  const context = React.useContext(AccessibilityContext);
  if (!context) throw new Error("useAccessibility must be used inside <AccessibilityProvider>");
  return context;
}

/** Browser speech synthesis: a real read-aloud feature that needs no server. */
export function useReadAloud() {
  const [speaking, setSpeaking] = React.useState(false);
  const [supported, setSupported] = React.useState(false);

  React.useEffect(() => {
    setSupported(typeof window !== "undefined" && "speechSynthesis" in window);
    return () => {
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  const stop = React.useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
    }
  }, []);

  const speak = React.useCallback(
    (text: string, language = "en") => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.lang = language;
      utterance.rate = 0.95;
      utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);
      setSpeaking(true);
      window.speechSynthesis.speak(utterance);
    },
    [],
  );

  return { speak, stop, speaking, supported };
}
