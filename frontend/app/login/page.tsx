"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import * as React from 'react';
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert, Button, Card, Field, Input } from "@/components/ui";
import { ApiError, apiOriginOverride, setApiOriginOverride } from "@/lib/api";
import { homeForRole, useAuth } from "@/lib/auth";

const schema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password"),
});

type FormValues = z.infer<typeof schema>;

const DEMO_ACCOUNTS = [
  { label: "Teacher", email: "teacher@greenfield.example.org" },
  { label: "Learner (Deaf)", email: "student@greenfield.example.org" },
  { label: "Blind learner", email: "blind.learner@greenfield.example.org" },
  { label: "AAC learner", email: "aac.learner@greenfield.example.org" },
  { label: "School admin", email: "admin@greenfield.example.org" },
  { label: "Platform admin", email: "platform@athena.example.org" },
];

function LoginScreen() {
  const { signIn, me } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = React.useState<string | null>(null);
  const [demoOpen, setDemoOpen] = React.useState(false);
  const [showConnection, setShowConnection] = React.useState(false);
  const [originDraft, setOriginDraft] = React.useState("");

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema) });

  React.useEffect(() => {
    if (me) router.replace(params.get("next") ?? homeForRole(me.role));
  }, [me, router, params]);

  async function onSubmit(values: FormValues) {
    setError(null);
    try {
      const result = await signIn(values.email, values.password);
      router.replace(params.get("next") ?? homeForRole(result.role));
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? "Email or password is incorrect."
          : err instanceof Error
            ? err.message
            : "Could not sign in.",
      );
    }
  }

  function useDemo(email: string) {
    setValue("email", email);
    setValue("password", "AthenaDemo#2026");
    setDemoOpen(false);
  }

  return (
    <main className="flex min-h-dvh flex-col lg:flex-row">
      <section className="hidden flex-1 flex-col justify-between bg-brand-700 px-12 py-14 text-white lg:flex">
        <div>
          <p className="flex items-center gap-2 text-lg font-semibold tracking-tight">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 items-center justify-center rounded-lg bg-white/15"
            >
              A
            </span>
            ATHENA
          </p>
          <h1 className="mt-16 max-w-md text-4xl font-semibold leading-tight">
            One lesson. Every language. Every learner.
          </h1>
          <p className="mt-5 max-w-md text-base text-brand-100">
            Generate a lesson once, then teach it in 149 registered languages and adapt it for
            blind, Deaf, non-speaking and multiply-disabled learners — with human review before
            anything is published.
          </p>
          <ul className="mt-10 space-y-3 text-sm text-brand-100">
            <li className="flex gap-2">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              Every school is isolated at the database level, not just in the interface.
            </li>
            <li className="flex gap-2">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              Learners can study downloaded lessons with no connection at all.
            </li>
            <li className="flex gap-2">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              AI output is labelled, reviewable and never published automatically.
            </li>
          </ul>
        </div>
        <p className="text-xs text-brand-200">
          “No learner should be excluded because of their language, disability, learning pace or
          access to technology.”
        </p>
      </section>

      <section className="flex flex-1 items-center justify-center px-5 py-12">
        <div className="w-full max-w-md">
          <div className="mb-8 lg:hidden">
            <p className="text-xl font-semibold tracking-tight text-ink">ATHENA</p>
            <p className="text-sm text-muted">Inclusive education platform</p>
          </div>
          <h2 className="text-2xl font-semibold tracking-tight text-ink">Sign in</h2>
          <p className="mt-1 text-sm text-muted">Use the account your school created for you.</p>

          <Card className="mt-6">
            <form className="space-y-4 px-5 py-5" method="post" action="#" onSubmit={handleSubmit(onSubmit)} noValidate>
              {error ? <Alert tone="danger" title="Sign in failed">{error}</Alert> : null}

              {showConnection ? (
                <div className="rounded-lg border border-line bg-slate-50 p-3">
                  <p className="text-xs text-muted">
                    The app could not reach the education API. If its address changed, paste the new
                    one here — this browser will use it from now on.
                  </p>
                  <Input
                    className="mt-2"
                    aria-label="API origin"
                    placeholder="https://your-api-host"
                    value={originDraft}
                    onChange={(event) => setOriginDraft(event.target.value)}
                  />
                  <div className="mt-2 flex gap-2">
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => {
                        setApiOriginOverride(originDraft);
                        window.location.reload();
                      }}
                      disabled={!originDraft.trim()}
                    >
                      Use this address
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setApiOriginOverride(null);
                        window.location.reload();
                      }}
                    >
                      Reset
                    </Button>
                  </div>
                </div>
              ) : null}
              <Field label="Email address" htmlFor="email" error={errors.email?.message} required>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  aria-invalid={Boolean(errors.email)}
                  {...register("email")}
                />
              </Field>
              <Field label="Password" htmlFor="password" error={errors.password?.message} required>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  aria-invalid={Boolean(errors.password)}
                  {...register("password")}
                />
              </Field>
              <Button type="submit" className="w-full" loading={isSubmitting}>
                Sign in
                <ArrowRight className="h-4 w-4" aria-hidden />
              </Button>
            </form>
          </Card>

          <p className="mt-5 text-sm text-muted">
            New school?{" "}
            <Link href="/register" className="font-medium text-brand-700 underline">
              Create an account
            </Link>
          </p>

          <div className="mt-8 rounded-lg border border-dashed border-line p-4">
            <button
              type="button"
              className="text-sm font-medium text-brand-700 underline"
              onClick={() => setDemoOpen((value) => !value)}
              aria-expanded={demoOpen}
            >
              {demoOpen ? "Hide" : "Show"} demonstration accounts
            </button>
            {demoOpen ? (
              <div className="mt-3">
                <p className="text-xs text-muted">
                  Demonstration data only. Password for every account:
                  <code className="ml-1 rounded bg-slate-100 px-1 py-0.5">AthenaDemo#2026</code>
                </p>
                <div className="mt-3 grid grid-cols-2 gap-2">
                  {DEMO_ACCOUNTS.map((account) => (
                    <Button
                      key={account.email}
                      type="button"
                      variant="secondary"
                      size="sm"
                      onClick={() => useDemo(account.email)}
                    >
                      {account.label}
                    </Button>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </section>
    </main>
  );
}
export default function LoginPage() {
  return (
    <React.Suspense
      fallback={
        <main className="flex min-h-dvh items-center justify-center px-6">
          <p role="status" className="text-sm text-muted">
            Preparing sign in…
          </p>
        </main>
      }
    >
      <LoginScreen />
    </React.Suspense>
  );
}
