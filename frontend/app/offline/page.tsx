export const metadata = { title: "Offline" };

export default function OfflinePage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-lg flex-col justify-center px-6 py-12">
      <p className="text-sm font-medium text-brand-700">ATHENA</p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight">You are offline</h1>
      <p className="mt-2 text-sm text-muted">
        This page is not available without a connection. Any lesson you downloaded is still stored on
        this device — open the app and go to <strong>Offline lessons</strong>.
      </p>
      <p className="mt-4 text-sm text-muted">
        Answers you wrote offline are safe on this device and will sync automatically when you
        reconnect. ATHENA will only say “synced” once the server has confirmed receipt.
      </p>
    </main>
  );
}
