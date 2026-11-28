"use client";

import * as SliderPrimitive from "@radix-ui/react-slider";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import * as React from "react";

import { cn } from "@/lib/utils";

/* ------------------------------------------------------------------- Tabs */
export const Tabs = TabsPrimitive.Root;

export function TabsList({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <TabsPrimitive.List
      className={cn("flex flex-wrap gap-1 rounded-lg border border-line bg-slate-50 p-1", className)}
    >
      {children}
    </TabsPrimitive.List>
  );
}

export function TabsTrigger({ value, children }: { value: string; children: React.ReactNode }) {
  return (
    <TabsPrimitive.Trigger
      value={value}
      className="rounded-md px-3 py-1.5 text-sm font-medium text-muted transition-colors data-[state=active]:bg-white data-[state=active]:text-ink data-[state=active]:shadow-sm"
    >
      {children}
    </TabsPrimitive.Trigger>
  );
}

export function TabsContent({ value, children }: { value: string; children: React.ReactNode }) {
  return (
    <TabsPrimitive.Content value={value} className="mt-4 focus-visible:outline-none">
      {children}
    </TabsPrimitive.Content>
  );
}

/* ----------------------------------------------------------------- Switch */
export function Switch({
  checked,
  onCheckedChange,
  label,
  description,
  id,
  disabled,
}: {
  checked: boolean;
  onCheckedChange: (value: boolean) => void;
  label: string;
  description?: string;
  id?: string;
  disabled?: boolean;
}) {
  const generated = React.useId();
  const inputId = id ?? generated;
  return (
    <div className="flex items-start justify-between gap-4 py-2">
      <div className="min-w-0">
        <label htmlFor={inputId} className="text-sm font-medium text-ink">
          {label}
        </label>
        {description ? <p className="mt-0.5 text-xs text-muted">{description}</p> : null}
      </div>
      <SwitchPrimitive.Root
        id={inputId}
        checked={checked}
        onCheckedChange={onCheckedChange}
        disabled={disabled}
        className={cn(
          "relative h-6 w-11 shrink-0 rounded-full border-2 border-transparent transition-colors",
          checked ? "bg-brand-600" : "bg-slate-300",
        )}
      >
        <SwitchPrimitive.Thumb
          className={cn(
            "block h-5 w-5 rounded-full bg-white shadow transition-transform",
            checked ? "translate-x-5" : "translate-x-0",
          )}
        />
      </SwitchPrimitive.Root>
    </div>
  );
}

/* ----------------------------------------------------------------- Slider */
export function Slider({
  value,
  onValueChange,
  min = 0.8,
  max = 2.5,
  step = 0.1,
  label,
  format,
  id,
}: {
  value: number;
  onValueChange: (value: number) => void;
  min?: number;
  max?: number;
  step?: number;
  label: string;
  format?: (value: number) => string;
  id?: string;
}) {
  const generated = React.useId();
  const inputId = id ?? generated;
  return (
    <div className="py-2">
      <div className="mb-2 flex items-center justify-between">
        <label htmlFor={inputId} className="text-sm font-medium text-ink">
          {label}
        </label>
        <output htmlFor={inputId} className="text-sm tabular-nums text-muted">
          {format ? format(value) : value.toFixed(1)}
        </output>
      </div>
      <SliderPrimitive.Root
        id={inputId}
        className="relative flex h-6 w-full touch-none items-center"
        value={[value]}
        min={min}
        max={max}
        step={step}
        onValueChange={([next]) => onValueChange(next)}
      >
        <SliderPrimitive.Track className="relative h-2 w-full grow rounded-full bg-slate-200">
          <SliderPrimitive.Range className="absolute h-full rounded-full bg-brand-600" />
        </SliderPrimitive.Track>
        <SliderPrimitive.Thumb
          className="block h-5 w-5 rounded-full border-2 border-brand-600 bg-white shadow focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-700"
          aria-label={label}
        />
      </SliderPrimitive.Root>
    </div>
  );
}
