"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import * as React from "react";

import { Alert, Button, Card, Field, Input, Select } from "@/components/ui";
import { ApiError, registerSchool } from "@/lib/api";

export default function RegisterPage() {
  const router = useRouter();
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [form, setForm] = React.useState({
    school_name: "",
    admin_full_name: "",
    admin_email: "",
    admin_password: "",
    country: "Nigeria",
    default_language: "en",
  });

  function update(key: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await registerSchool(form);
      router.replace("/admin");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the school");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-xl flex-col justify-center px-5 py-12">
      <div className="mb-6">
        <p className="text-sm font-medium text-brand-700">ATHENA</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Create a school account</h1>
        <p className="mt-1 text-sm text-muted">
          You will be the first administrator. Add teachers and learners afterwards.
        </p>
      </div>

      <Card>
        <form className="space-y-4 px-5 py-5" onSubmit={onSubmit}>
          {error ? <Alert tone="danger" title="Could not create the account">{error}</Alert> : null}

          <Field label="School name" htmlFor="school_name" required>
            <Input
              id="school_name"
              required
              value={form.school_name}
              onChange={(event) => update("school_name", event.target.value)}
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Country" htmlFor="country">
              <Input
                id="country"
                value={form.country}
                onChange={(event) => update("country", event.target.value)}
              />
            </Field>
            <Field label="Default language" htmlFor="default_language" hint="Learners can change this later.">
              <Select
                id="default_language"
                value={form.default_language}
                onChange={(event) => update("default_language", event.target.value)}
              >
                <option value="en">English</option>
                <option value="yo">Yorùbá</option>
                <option value="ha">Hausa</option>
                <option value="ig">Igbo</option>
                <option value="pcm">Nigerian Pidgin</option>
                <option value="fr">Français</option>
                <option value="sw">Kiswahili</option>
                <option value="ar">العربية</option>
              </Select>
            </Field>
          </div>

          <Field label="Your name" htmlFor="admin_full_name" required>
            <Input
              id="admin_full_name"
              required
              value={form.admin_full_name}
              onChange={(event) => update("admin_full_name", event.target.value)}
            />
          </Field>

          <Field label="Your email" htmlFor="admin_email" required>
            <Input
              id="admin_email"
              type="email"
              required
              value={form.admin_email}
              onChange={(event) => update("admin_email", event.target.value)}
            />
          </Field>

          <Field
            label="Password"
            htmlFor="admin_password"
            required
            hint="At least 10 characters. Use a passphrase you do not use elsewhere."
          >
            <Input
              id="admin_password"
              type="password"
              required
              minLength={10}
              value={form.admin_password}
              onChange={(event) => update("admin_password", event.target.value)}
            />
          </Field>

          <Button type="submit" className="w-full" loading={busy}>
            Create school account
          </Button>
        </form>
      </Card>

      <p className="mt-5 text-sm text-muted">
        Already registered?{" "}
        <Link href="/login" className="font-medium text-brand-700 underline">
          Sign in
        </Link>
      </p>
    </main>
  );
}
