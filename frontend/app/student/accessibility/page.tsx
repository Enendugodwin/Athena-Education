"use client";

import { Accessibility, Ear, Eye, Keyboard, MessageSquare, ShieldCheck, Sparkles } from "lucide-react";
import Link from "next/link";
import * as React from "react";

import { Alert, Badge, Button, Card, CardBody, CardHeader, LoadingBlock, PageHeader, Select } from "@/components/ui";
import { Slider, Switch } from "@/components/ui/controls";
import { api } from "@/lib/api";
import { useAccessibility } from "@/lib/a11y";
import { useToast } from "@/lib/toast";
import type { AacBoard, LanguageSummary } from "@/lib/types";
import { useResource } from "@/lib/useResource";

export default function AccessibilitySettingsPage() {
  const { profile, save, saving, loading, board, reload, error } = useAccessibility();
  const toast = useToast();
  const { data: languages } = useResource<{ languages: LanguageSummary[] }>(() => api("/languages"));

  async function makeBoard() {
    try {
      await api<AacBoard>("/aac-boards/template", { method: "POST" });
      await save({ aac_enabled: true });
      await reload();
      toast.success("Symbol board created", "It is now available in lessons and assessments.");
    } catch (err) {
      toast.error("Could not create the board", err instanceof Error ? err.message : undefined);
    }
  }

  if (loading) {
    return (
      <Card>
        <LoadingBlock label="Loading your settings" />
      </Card>
    );
  }

  return (
    <>
      <PageHeader
        title="My accessibility settings"
        description="Everything here is your choice. You never need a diagnosis, a label or permission from anyone to turn a feature on."
        actions={
          <Badge tone={saving ? "info" : "success"}>{saving ? "Saving…" : "Saved automatically"}</Badge>
        }
      />

      <Card className="mb-6">
        <CardHeader
          title="Quick settings"
          description="Optional starting points, not disability labels. They add helpful settings; you can combine or change them any time."
        />
        <CardBody className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <Button
            type="button"
            variant="secondary"
            className="min-h-12 justify-start"
            onClick={() => void save({ font_scale: 1.25, high_contrast: true, audio_descriptions: true, math_accessible: true })}
          >
            Easier to see and read
          </Button>
          <Button
            type="button"
            variant="secondary"
            className="min-h-12 justify-start"
            onClick={() => void save({ captions_enabled: true, transcripts_enabled: true, visual_notifications: true, caption_size: 1.2 })}
          >
            Captions and visual alerts
          </Button>
          <Button
            type="button"
            variant="secondary"
            className="min-h-12 justify-start"
            onClick={() => void save({ aac_enabled: true, text_only_input: true, keyboard_navigation: true, extended_time: true })}
          >
            More ways to answer
          </Button>
          <Button
            type="button"
            variant="secondary"
            className="min-h-12 justify-start"
            onClick={() => void save({ simplified_language: true, reduced_motion: true, font_scale: 1.2, extended_time: true })}
          >
            Calm pace and less motion
          </Button>
        </CardBody>
      </Card>
      {error ? <Alert tone="danger" title="Settings need attention">{error}</Alert> : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <Eye className="h-4 w-4" aria-hidden /> Seeing and reading
              </span>
            }
            description="For blind and low-vision learners, and anyone who reads better with more space."
          />
          <CardBody>
            <Slider
              label="Text size"
              value={profile.font_scale}
              min={0.9}
              max={2}
              step={0.1}
              format={(value) => `${Math.round(value * 100)}%`}
              onValueChange={(value) => void save({ font_scale: value })}
            />
            <Switch
              label="High contrast"
              description="Black text on white, stronger borders, underlined links."
              checked={profile.high_contrast}
              onCheckedChange={(value) => void save({ high_contrast: value })}
            />
            <Switch
              label="Optimise for a screen reader"
              description="Adds landmark labels and short, linear reading order. It does not replace NVDA, VoiceOver or TalkBack."
              checked={profile.screen_reader_optimized}
              onCheckedChange={(value) => void save({ screen_reader_optimized: value })}
            />
            <Switch
              label="Describe images and diagrams"
              description="Shows the written description of every diagram under the image."
              checked={profile.audio_descriptions}
              onCheckedChange={(value) => void save({ audio_descriptions: value })}
            />
            <Switch
              label="Accessible mathematics"
              description="Equations are presented as readable text as well as symbols."
              checked={profile.math_accessible}
              onCheckedChange={(value) => void save({ math_accessible: value })}
            />
            <Switch
              label="Keyboard only"
              description="Every action has a visible focus outline and a keyboard path."
              checked={profile.keyboard_navigation}
              onCheckedChange={(value) => void save({ keyboard_navigation: value })}
            />
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <Ear className="h-4 w-4" aria-hidden /> Hearing and captions
              </span>
            }
            description="Nothing in ATHENA uses audio as the only way to get information."
          />
          <CardBody>
            <Switch
              label="Captions"
              description="Show captions on every video and audio item."
              checked={profile.captions_enabled}
              onCheckedChange={(value) => void save({ captions_enabled: value })}
            />
            <Switch
              label="Transcripts"
              description="Show a full written transcript under audio."
              checked={profile.transcripts_enabled}
              onCheckedChange={(value) => void save({ transcripts_enabled: value })}
            />
            <Slider
              label="Caption size"
              value={profile.caption_size}
              min={0.9}
              max={2}
              step={0.1}
              format={(value) => `${Math.round(value * 100)}%`}
              onValueChange={(value) => void save({ caption_size: value })}
            />
            <Switch
              label="Visual notifications"
              description="Show an on-screen message instead of relying on sound."
              checked={profile.visual_notifications}
              onCheckedChange={(value) => void save({ visual_notifications: value })}
            />
            <div className="mt-3">
              <label htmlFor="sign-language" className="mb-1 block text-sm font-medium text-ink">
                Sign language preference
              </label>
              <Select
                id="sign-language"
                value={profile.sign_language_code ?? ""}
                onChange={(event) => void save({ sign_language_code: event.target.value || null })}
              >
                <option value="">No preference</option>
                <option value="nsg">Nigerian Sign Language (NSL)</option>
                <option value="asl">American Sign Language (ASL)</option>
              </Select>
              <p className="mt-1 text-xs text-muted">
                Sign-language videos are only shown when a qualified reviewer has verified them.
                ATHENA never generates sign language automatically.
              </p>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4" aria-hidden /> Speaking and answering
              </span>
            }
            description="For non-speaking learners and anyone who prefers not to use a microphone."
          />
          <CardBody>
            <Switch
              label="Symbol board (AAC)"
              description="Show a symbol board beside lessons and questions."
              checked={profile.aac_enabled}
              onCheckedChange={(value) => void save({ aac_enabled: value })}
            />
            <Switch
              label="Text-only answers"
              description="Never ask for a spoken answer."
              checked={profile.text_only_input}
              onCheckedChange={(value) => void save({ text_only_input: value })}
            />
            <Switch
              label="Speak my answers out loud"
              description="Uses your device voice to read what you have written."
              checked={profile.tts_output}
              onCheckedChange={(value) => void save({ tts_output: value })}
            />
            <Switch
              label="Enable optional voice input"
              description="Dictate into supported browsers after you press the microphone button. ATHENA receives only submitted text; browser speech services may process audio. Typing and AAC remain available."
              checked={profile.voice_input_enabled}
              onCheckedChange={(value) => void save({ voice_input_enabled: value })}
            />
            <div className="mt-4 rounded-lg border border-line bg-slate-50 p-3">
              <p className="text-sm font-medium text-ink">
                {board ? `Your board: ${board.name}` : "You do not have a symbol board yet"}
              </p>
              <p className="mt-1 text-xs text-muted">
                A starter board has core words such as help, yes, no and finished.
              </p>
              <Button variant="secondary" size="sm" className="mt-2" onClick={makeBoard}>
                {board ? "Create another board" : "Create a starter board"}
              </Button>
            </div>
          </CardBody>
        </Card>

        <Card>
          <CardHeader
            title={
              <span className="flex items-center gap-2">
                <Sparkles className="h-4 w-4" aria-hidden /> Pace and language
              </span>
            }
            description="Learners with several requirements can combine every option on this page."
          />
          <CardBody>
            <div className="mb-4">
              <label htmlFor="preferred-language" className="mb-1 block text-sm font-medium text-ink">
                Lesson language
              </label>
              <Select
                id="preferred-language"
                value={profile.language_code}
                onChange={(event) => void save({ language_code: event.target.value })}
              >
                {(languages?.languages ?? []).map((language) => (
                  <option key={language.code} value={language.code}>
                    {language.name} ({language.native_name})
                  </option>
                ))}
              </Select>
              <p className="mt-1 text-xs text-muted">
                If a lesson has not been approved in this language yet, ATHENA shows the original
                and tells you. It never invents a translation.
              </p>
            </div>

            <div className="mb-4">
              <label htmlFor="pace" className="mb-1 block text-sm font-medium text-ink">
                Learning pace
              </label>
              <Select
                id="pace"
                value={profile.preferred_pace}
                onChange={(event) =>
                  void save({ preferred_pace: event.target.value as "slow" | "standard" | "fast" })
                }
              >
                <option value="slow">Slower — more time, smaller steps</option>
                <option value="standard">Standard</option>
                <option value="fast">Faster — more challenge</option>
              </Select>
            </div>

            <div className="mb-4">
              <label htmlFor="format" className="mb-1 block text-sm font-medium text-ink">
                Preferred way to learn
              </label>
              <Select
                id="format"
                value={profile.preferred_format}
                onChange={(event) =>
                  void save({
                    preferred_format: event.target.value as "text" | "audio" | "visual" | "mixed",
                  })
                }
              >
                <option value="text">Reading</option>
                <option value="audio">Listening</option>
                <option value="visual">Visual</option>
                <option value="mixed">A mix</option>
              </Select>
            </div>

            <Switch
              label="Simpler language"
              description="The tutor and lessons use shorter sentences and common words."
              checked={profile.simplified_language}
              onCheckedChange={(value) => void save({ simplified_language: value })}
            />
            <Switch
              label="Extra time in assessments"
              description="Doubles the time allowance. Your score is not penalised."
              checked={profile.extended_time}
              onCheckedChange={(value) => void save({ extended_time: value })}
            />
            <Switch
              label="Reduce motion"
              description="Turns off animation and smooth scrolling."
              checked={profile.reduced_motion}
              onCheckedChange={(value) => void save({ reduced_motion: value })}
            />
          </CardBody>
        </Card>
      </div>

      <div className="mt-6 space-y-3">
        <Alert tone="info" title="Your settings stay yours">
          These preferences are stored against your account only. Teachers see the accommodations
          you need to be supported — such as extra time — and never a diagnosis.
        </Alert>
        <div className="flex flex-wrap items-center gap-3 text-sm text-muted">
          <ShieldCheck className="h-4 w-4" aria-hidden />
          <span>
            Tested with keyboard navigation, NVDA and VoiceOver reading order.{" "}
            <Link href="/accessibility-statement" className="underline">
              Read the accessibility statement
            </Link>
          </span>
          <span className="inline-flex items-center gap-1">
            <Accessibility className="h-4 w-4" aria-hidden />
            <Keyboard className="h-4 w-4" aria-hidden />
          </span>
        </div>
      </div>
    </>
  );
}
