"use client";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const offline = /reach the Handlooms server|taking too long/i.test(error.message);
  return (
    <main className="grid min-h-screen place-items-center bg-mist px-4 text-center">
      <div className="max-w-lg">
        <h1 className="text-4xl">{offline ? "The catalogue server isn't responding" : "This page couldn't load"}</h1>
        <p className="mt-3 text-muted">
          {offline
            ? "Our catalogue is temporarily unavailable. Please try again in a few minutes, or contact us on WhatsApp."
            : "Something went wrong while loading. Try again in a moment."}
        </p>
        <button onClick={reset} className="mt-8 rounded-md bg-ink px-6 py-3 font-semibold text-white">Try again</button>
      </div>
    </main>
  );
}
