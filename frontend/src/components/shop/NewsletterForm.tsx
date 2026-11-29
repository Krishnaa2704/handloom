"use client";

import { useState } from "react";

import { api, ApiError } from "@/lib/api";

export function NewsletterForm({ dark = false }: { dark?: boolean }) {
  const [email, setEmail] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [msg, setMsg] = useState("");
  return (
    <form
      className="flex flex-col gap-2 sm:flex-row"
      onSubmit={async (e) => {
        e.preventDefault();
        setState("busy");
        try {
          await api("/newsletter", { body: { email, website: (e.currentTarget.elements.namedItem("website") as HTMLInputElement)?.value } });
          setState("done");
          setMsg("Subscribed. New weaves will reach your inbox once a month.");
          setEmail("");
        } catch (err) {
          setState("error");
          setMsg(err instanceof ApiError && err.code === "validation_error" ? "Enter a valid email address." : (err as Error).message);
        }
      }}
    >
      <label htmlFor="nl-email" className="sr-only">Email address</label>
      <input
        id="nl-email"
        type="email"
        required
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        placeholder="Your email"
        className={`min-w-0 flex-1 rounded-md border px-4 py-3 ${dark ? "border-white/30 bg-white/10 text-white placeholder:text-white/60" : "border-line bg-white"}`}
      />
      <input type="text" name="website" tabIndex={-1} autoComplete="off" className="hidden" aria-hidden="true" />
      <button disabled={state === "busy"} className="rounded-md bg-zari px-6 py-3 font-semibold text-ink hover:bg-zari-light disabled:opacity-60">
        {state === "busy" ? "Subscribing…" : "Subscribe"}
      </button>
      {msg && <p role="status" className={`basis-full text-sm ${state === "error" ? "text-rani" : dark ? "text-zari-light" : "text-parrot"}`}>{msg}</p>}
    </form>
  );
}
