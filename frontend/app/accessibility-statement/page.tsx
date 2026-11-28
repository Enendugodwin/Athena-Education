export const metadata = { title: "Accessibility statement" };

export default function AccessibilityStatement() {
  return (
    <main className="mx-auto max-w-3xl px-5 py-12">
      <p className="text-sm font-medium text-brand-700">ATHENA</p>
      <h1 className="mt-1 text-3xl font-semibold tracking-tight">Accessibility statement</h1>
      <p className="mt-2 text-sm text-muted">
        This statement is written by the team that builds ATHENA. It describes what has been
        implemented and tested, and what has not. We update it as the platform changes.
      </p>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">Conformance target</h2>
        <p className="text-sm text-slate-700">
          ATHENA targets <strong>WCAG 2.2 level AA</strong>. Accessibility is built into the
          components (semantic landmarks, visible focus, labelled form controls, keyboard paths,
          text alternatives) rather than added as a separate mode.
        </p>
      </section>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">What is implemented</h2>
        <ul className="list-disc space-y-1 pl-6 text-sm text-slate-700">
          <li>Keyboard-only operation of every workflow, with a skip link and visible focus rings.</li>
          <li>Adjustable text size, high-contrast theme and reduced-motion mode.</li>
          <li>Text alternatives for every diagram, enforced at generation time.</li>
          <li>Captions and transcripts generated from lesson text; nothing is audio-only.</li>
          <li>A symbol board (AAC) and text-only answering; no microphone is ever required.</li>
          <li>Read-aloud using the device’s own speech synthesis, including offline.</li>
          <li>Combined settings: a learner can use a screen reader, captions and AAC together.</li>
          <li>No medical diagnosis is requested or stored to enable any feature.</li>
        </ul>
      </section>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">What is not claimed</h2>
        <ul className="list-disc space-y-1 pl-6 text-sm text-slate-700">
          <li>
            ATHENA does not replace NVDA, VoiceOver or TalkBack. It is designed to work with them; it
            is not a screen reader itself.
          </li>
          <li>
            ATHENA does not generate sign language. Sign-language videos are only shown when a
            qualified reviewer has verified them, and the registry reports “none” until then.
          </li>
          <li>
            Machine translation is labelled as machine translation. Nothing reaches a learner without
            a teacher approving that language version.
          </li>
          <li>
            Audio lessons require a text-to-speech provider. When none is configured, ATHENA says so
            instead of pretending and offers in-browser read-aloud instead.
          </li>
        </ul>
      </section>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">Testing</h2>
        <p className="text-sm text-slate-700">
          Automated checks run in the test suite (axe-core on key pages, keyboard-path tests, offline
          synchronisation tests). Manual review with NVDA and VoiceOver reading order is part of the
          release checklist. Where a feature has not been verified with a real assistive technology,
          it is not reported as verified.
        </p>
      </section>

      <section className="mt-8 space-y-3">
        <h2 className="text-xl font-semibold">Feedback</h2>
        <p className="text-sm text-slate-700">
          If something blocks you, that is a defect, not a limitation of your device. Report it to
          your school administrator or the platform operator, naming the page and what you expected.
        </p>
      </section>
    </main>
  );
}
