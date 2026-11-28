"use client";

import * as React from "react";

import { AccessibilityProvider } from "@/lib/a11y";
import { AuthProvider, useAuth } from "@/lib/auth";
import { ToastProvider } from "@/lib/toast";

function A11yBridge({ children }: { children: React.ReactNode }) {
  const { me } = useAuth();
  return (
    <AccessibilityProvider enabled={Boolean(me)}>{children}</AccessibilityProvider>
  );
}

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <AuthProvider>
        <A11yBridge>{children}</A11yBridge>
      </AuthProvider>
    </ToastProvider>
  );
}
