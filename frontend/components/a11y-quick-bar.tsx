"use client";

import { Accessibility, Check, Contrast, Type } from "lucide-react";
import * as React from "react";

import { Dialog, DialogContent, DialogTrigger } from "@/components/ui/dialog";
import { Button } from "@/components/ui";
import { Slider, Switch } from "@/components/ui/controls";
import { useAccessibility } from "@/lib/a11y";

export function A11yQuickBar() {
  const { profile, save, saving } = useAccessibility();
  const [open, setOpen] = React.useState(false);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="secondary" size="sm" aria-label="Open accessibility settings">
          <Accessibility className="h-4 w-4" aria-hidden />
          <span className="hidden sm:inline">Accessibility</span>
        </Button>
      </DialogTrigger>
      <DialogContent
        title="Accessibility settings"
        description="Changes apply immediately and are saved to your profile."
      >
        <div className="space-y-2">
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
            description="Stronger borders, pure black text and white backgrounds."
            checked={profile.high_contrast}
            onCheckedChange={(value) => void save({ high_contrast: value })}
          />
          <Switch
            label="Reduce motion"
            description="Stops animation and smooth scrolling."
            checked={profile.reduced_motion}
            onCheckedChange={(value) => void save({ reduced_motion: value })}
          />
          <Switch
            label="Captions in video"
            description="Shows captions and a transcript for any media."
            checked={profile.captions_enabled}
            onCheckedChange={(value) => void save({ captions_enabled: value })}
          />
          <Switch
            label="Symbol board (AAC)"
            description="Shows a symbol board in lessons and assessments."
            checked={profile.aac_enabled}
            onCheckedChange={(value) => void save({ aac_enabled: value })}
          />
          <Switch
            label="Read aloud"
            description="Uses your browser voice to read lesson text. No server needed."
            checked={profile.tts_output}
            onCheckedChange={(value) => void save({ tts_output: value })}
          />
        </div>
        <p className="mt-4 flex items-center gap-2 text-xs text-muted">
          {saving ? "Saving…" : <><Check className="h-3.5 w-3.5" aria-hidden /> Saved</>}
          <span className="inline-flex items-center gap-1">
            <Type className="h-3.5 w-3.5" aria-hidden /> <Contrast className="h-3.5 w-3.5" aria-hidden />
          </span>
        </p>
      </DialogContent>
    </Dialog>
  );
}
