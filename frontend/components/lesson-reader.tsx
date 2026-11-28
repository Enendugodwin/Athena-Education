"use client";

import { Check, Download, MessageSquare, Pause, Play, Volume2 } from "lucide-react";
import * as React from "react";

import { Badge, Button, Card, CardBody, CardHeader, Progress } from "@/components/ui";
import { useAccessibility, useReadAloud } from "@/lib/a11y";
import type { Block, LessonAsset, LessonContent } from "@/lib/types";
import { useToast } from "@/lib/toast";


function BlockView({ block, image }: { block: Block; image?: LessonAsset }) {
  const alt = (block.accessibility?.alt_text as string | undefined) ?? null;
  const longDescription = (block.accessibility?.long_description as string | undefined) ?? null;
  const structured = block.structured ?? {};
  const entries = Object.entries(structured).filter(([, value]) => value !== null && value !== undefined);

  if (block.block_type === "objectives") {
    const items = block.body.split("\n").filter((line) => line.trim());
    return (
      <section aria-labelledby={`${block.block_key}-h`} className="print-block">
        {block.heading ? (
          <h2 id={`${block.block_key}-h`} className="mb-2 text-lg font-semibold">
            {block.heading}
          </h2>
        ) : null}
        <ul className="list-disc space-y-1 pl-6">
          {items.map((item, index) => (
            <li key={index}>{item.replace(/^[-\u2022]\s*/, "")}</li>
          ))}
        </ul>
      </section>
    );
  }

  if (block.block_type === "diagram") {
    return (
      <figure
        className="rounded-lg border border-brand-200 bg-brand-50/60 p-4"
        aria-labelledby={`${block.block_key}-fig`}
      >
        <figcaption id={`${block.block_key}-fig`} className="text-sm font-semibold text-brand-900">
          {block.heading ?? "Diagram description"}
        </figcaption>
        {image ? (
          <img
            src={image.url ?? ""}
            alt={image.alt_text ?? alt ?? block.heading ?? "Lesson diagram"}
            className="mt-3 w-full rounded-lg border border-brand-200 bg-white"
            loading="lazy"
          />
        ) : null}
        <p className="mt-2 text-sm text-slate-800">{block.body}</p>
        {alt ? (
          <div className="mt-3 rounded border border-brand-200 bg-white p-3">
            <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">
              Text description
            </p>
            <p className="mt-1 text-sm">{alt}</p>
            {longDescription ? <p className="mt-2 text-sm text-muted">{longDescription}</p> : null}
          </div>
        ) : (
          <p className="mt-3 text-xs text-warning-600">
            No text alternative was provided for this figure. Please tell your teacher.
          </p>
        )}
      </figure>
    );
  }

  return (
    <section aria-labelledby={`${block.block_key}-h`} className="print-block">
      {block.heading ? (
        <h2 id={`${block.block_key}-h`} className="mb-2 text-lg font-semibold">
          {block.heading}
        </h2>
      ) : null}
      <div className="whitespace-pre-line text-[1.02rem] leading-relaxed text-slate-800">{block.body}</div>
      {entries.length > 0 ? (
        <dl className="mt-3 grid gap-2 rounded-lg bg-slate-50 p-3 text-sm sm:grid-cols-2">
          {entries.map(([key, value]) => (
            <div key={key}>
              <dt className="text-xs font-semibold uppercase tracking-wide text-muted">
                {key.replace(/_/g, " ")}
              </dt>
              <dd className="text-ink">
                {Array.isArray(value) ? (
                  <ul className="space-y-1">
                    {value.map((item, index) => (
                      <li key={index}>
                        {typeof item === "object" && item !== null ? (
                          <span>
                            <span className="font-medium">
                              {String((item as Record<string, unknown>).name ?? "")}
                            </span>
                            {item && (item as Record<string, unknown>).role ? (
                              <span className="text-slate-600">
                                {" — "}
                                {String((item as Record<string, unknown>).role)}
                              </span>
                            ) : null}
                          </span>
                        ) : (
                          String(item)
                        )}
                      </li>
                    ))}
                  </ul>
                ) : typeof value === "object" && value !== null ? (
                  String(JSON.stringify(value))
                ) : (
                  String(value)
                )}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
    </section>
  );
}

function spokenText(content: LessonContent) {
  const parts = [content.title, content.summary ?? ""];
  for (const block of content.blocks) {
    if (block.heading) parts.push(block.heading);
    if (block.body) parts.push(block.body);
    const alt = block.accessibility?.alt_text as string | undefined;
    if (alt) parts.push(alt);
  }
  return parts.filter(Boolean).join(". ");
}

export function LessonReader({
  content,
  onSaveOffline,
  saving,
}: {
  content: LessonContent;
  onSaveOffline?: () => void;
  saving?: boolean;
}) {
  const { profile } = useAccessibility();
  const { speak, stop, speaking, supported } = useReadAloud();
  const toast = useToast();
  const [viewed, setViewed] = React.useState<string[]>([]);

  const audioAsset = content.assets.find((asset) => asset.kind === "audio");
  const captionAsset = content.assets.find((asset) => asset.kind === "captions");

  // One photograph of the topic, licence-checked, shown above the lesson body with
  // its attribution. Diagrams stay separate and labelled.
  const topicPhoto = React.useMemo(
    () =>
      content.assets.find(
        (asset) => asset.kind === "image" && !asset.block_key && asset.url,
      ),
    [content.assets],
  );

  // Images are attached to the block they illustrate; a block without one still
  // renders its written description rather than an empty frame.
  const diagramByBlock = React.useMemo(() => {
    const map: Record<string, LessonAsset> = {};
    for (const asset of content.assets) {
      if ((asset.kind === "diagram" || asset.kind === "image") && asset.block_key && asset.url) {
        map[asset.block_key] = asset;
      }
    }
    return map;
  }, [content.assets]);

  React.useEffect(() => {
    return () => stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const progress = content.blocks.length
    ? Math.round((viewed.length / content.blocks.length) * 100)
    : 0;

  function markViewed(block: Block) {
    setViewed((current) => (current.includes(block.block_key) ? current : [...current, block.block_key]));
  }

  function toggleReadAloud() {
    if (speaking) {
      stop();
      return;
    }
    if (!supported) {
      toast.error("This browser has no speech synthesis", "Try a different browser or use the audio version if your teacher added one.");
      return;
    }
    speak(spokenText(content), content.language);
    toast.info("Reading aloud", "Uses your device voice. Press pause to stop.");
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <article className="min-w-0 space-y-6">
        <Card>
          <CardBody className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="brand">{content.subject}</Badge>
              <Badge>{content.grade_level}</Badge>
              <Badge tone={content.language_available ? "success" : "warning"}>
                {content.language.toUpperCase()}
                {content.language_available ? " available" : " not available"}
              </Badge>
              <Badge>{content.duration_minutes} min</Badge>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">{content.title}</h1>
            {content.summary ? <p className="text-slate-700">{content.summary}</p> : null}

            {content.fallback_used ? (
              <p role="status" className="rounded-lg border border-amber-200 bg-warning-50 px-3 py-2 text-sm text-amber-900">
                This lesson has not been approved in {content.requested_language.toUpperCase()} yet,
                so you are reading the {content.source_language.toUpperCase()} version. Nothing has
                been translated automatically behind your back.
              </p>
            ) : null}

            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" onClick={toggleReadAloud} aria-pressed={speaking}>
                {speaking ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
                {speaking ? "Pause reading" : "Read aloud"}
              </Button>
              {audioAsset?.url ? (
                <a className="inline-flex items-center gap-2 text-sm font-medium text-brand-700 underline" href={audioAsset.url}>
                  <Volume2 className="h-4 w-4" aria-hidden /> Audio version
                </a>
              ) : null}
              {onSaveOffline ? (
                <Button variant="secondary" size="sm" onClick={onSaveOffline} loading={saving}>
                  <Download className="h-4 w-4" aria-hidden /> Save for offline
                </Button>
              ) : null}
              <span className="text-xs text-muted">Version {content.version}</span>
            </div>

            <Progress value={progress} label="Blocks you have opened" tone="success" />
          </CardBody>
        </Card>

        {audioAsset?.url ? (
          <Card>
            <CardHeader title="Listen to this lesson" description="Captions are shown under the player." />
            <CardBody>
              <audio controls className="w-full" src={audioAsset.url} aria-describedby="audio-transcript">
                {captionAsset?.url ? (
                  <track kind="captions" src={captionAsset.url} srcLang={content.language} label="Captions" default />
                ) : null}
                Your browser does not support audio playback.
              </audio>
              {audioAsset.transcript || captionAsset?.transcript ? (
                <details className="mt-3" id="audio-transcript">
                  <summary className="cursor-pointer text-sm font-medium text-brand-700">
                    Read the transcript
                  </summary>
                  <pre className="caption-track mt-2 whitespace-pre-wrap rounded bg-slate-50 p-3 text-sm">
                    {audioAsset.transcript ?? captionAsset?.transcript}
                  </pre>
                </details>
              ) : null}
            </CardBody>
          </Card>
        ) : null}

        <div className="space-y-6">
          {topicPhoto?.url ? (
            <figure className="overflow-hidden rounded-[var(--radius-card)] border border-line bg-surface">
              <img
                src={topicPhoto.url}
                alt={topicPhoto.alt_text ?? content.title}
                className="max-h-72 w-full bg-slate-100 object-cover"
                loading="lazy"
              />
              <figcaption className="border-t border-line px-4 py-2 text-xs text-muted">
                {topicPhoto.caption ? <span className="text-ink">{topicPhoto.caption}. </span> : null}
                {topicPhoto.credit ? `Photo: ${topicPhoto.credit}` : "Photograph"}
                {topicPhoto.source_page ? (
                  <>
                    {" · "}
                    <a href={topicPhoto.source_page} className="underline" target="_blank" rel="noreferrer">
                      source
                    </a>
                  </>
                ) : null}
              </figcaption>
            </figure>
          ) : null}

          {content.blocks.map((block) => (
            <div
              key={block.block_key}
              onFocusCapture={() => markViewed(block)}
              onClick={() => markViewed(block)}
              tabIndex={-1}
              className="rounded-[var(--radius-card)] border border-line bg-surface px-5 py-4"
            >
              <BlockView block={block} image={diagramByBlock[block.block_key]} />
            </div>
          ))}
        </div>

        {content.assessments.length > 0 ? (
          <Card>
            <CardHeader
              title="Check your understanding"
              description="You can answer with a keyboard, touch, a switch or your symbol board — no microphone needed."
            />
            <CardBody>
              <ul className="space-y-2">
                {content.assessments.map((assessment) => (
                  <li key={assessment.id} className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-medium text-ink">{assessment.title}</span>
                    <a
                      href={`/student/assessments/${assessment.id}`}
                      className="inline-flex items-center gap-1 text-sm font-medium text-brand-700 underline"
                    >
                      Start <Check className="h-3.5 w-3.5" aria-hidden />
                    </a>
                  </li>
                ))}
              </ul>
            </CardBody>
          </Card>
        ) : null}
      </article>

      <aside className="space-y-4" aria-label="Lesson tools">
        <Card>
          <CardHeader title="Reading settings" level={2} />
          <CardBody className="space-y-2 text-sm text-muted">
            <p>Text size: {Math.round(profile.font_scale * 100)}%</p>
            <p>High contrast: {profile.high_contrast ? "on" : "off"}</p>
            <p>Captions: {profile.captions_enabled ? "on" : "off"}</p>
            <a href="/student/accessibility" className="font-medium text-brand-700 underline">
              Change settings
            </a>
          </CardBody>
        </Card>

        {profile.aac_enabled ? (
          <Card>
            <CardHeader
              title="Talk with symbols"
              description="Tap a symbol to build a sentence. It speaks with your device voice."
              level={2}
            />
            <CardBody>
              <AacMiniBoard language={content.language} />
            </CardBody>
          </Card>
        ) : null}

        {profile.transcripts_enabled && !audioAsset?.transcript ? (
          <Card>
            <CardHeader title="Transcript" level={2} />
            <CardBody>
              <p className="text-sm text-muted">
                No transcript has been generated for this lesson yet. Ask your teacher to add
                captions from the lesson page.
              </p>
            </CardBody>
          </Card>
        ) : null}
      </aside>
    </div>
  );
}

function AacMiniBoard({ language }: { language: string }) {
  const [sentence, setSentence] = React.useState<Array<{ label: string; say: string }>>([]);
  const { speak } = useReadAloud();

  const symbols = [
    { label: "I", say: "I" },
    { label: "want", say: "want" },
    { label: "help", say: "I need help" },
    { label: "don't understand", say: "I do not understand" },
    { label: "again", say: "again please" },
    { label: "finished", say: "I am finished" },
    { label: "more time", say: "I need more time" },
    { label: "yes", say: "yes" },
    { label: "no", say: "no" },
  ];

  return (
    <div>
      <div
        className="mb-3 min-h-12 rounded-lg border border-line bg-slate-50 p-2 text-sm"
        role="status"
        aria-live="polite"
      >
        {sentence.length ? sentence.map((part) => part.say).join(" ") : "Tap symbols to build a message."}
      </div>
      <div className="grid grid-cols-3 gap-2">
        {symbols.map((symbol) => (
          <button
            key={symbol.label}
            type="button"
            onClick={() => setSentence((current) => [...current, symbol])}
            className="min-h-14 rounded-lg border border-brand-200 bg-white px-2 py-1 text-xs font-medium text-brand-900 hover:bg-brand-50"
          >
            {symbol.label}
          </button>
        ))}
      </div>
      <div className="mt-3 flex gap-2">
        <Button
          size="sm"
          onClick={() => sentence.length && speak(sentence.map((p) => p.say).join(" "), language)}
        >
          <MessageSquare className="h-4 w-4" aria-hidden /> Speak
        </Button>
        <Button variant="secondary" size="sm" onClick={() => setSentence([])}>
          Clear
        </Button>
      </div>
    </div>
  );
}

