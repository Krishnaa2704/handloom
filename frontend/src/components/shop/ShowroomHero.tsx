"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { mediaUrl } from "@/lib/api";
import { money } from "@/lib/format";
import type { ProductCard } from "@/lib/types";

const AUTOPLAY_MS = 4000;
const SWIPE_PX = 50;
const FALLBACK_TONE = "#6d1a24";

/** True for pale colours such as ivory or cream (relative luminance above ~0.6). */
function isLight(hex: string) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return false;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.6;
}

/** Signed distance from the active slide on a circular track, e.g. -1 = just left of centre. */
function offset(i: number, active: number, n: number) {
  let d = (i - active) % n;
  if (d > n / 2) d -= n;
  if (d < -n / 2) d += n;
  return d;
}

function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const q = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(q.matches);
    update();
    q.addEventListener("change", update);
    return () => q.removeEventListener("change", update);
  }, []);
  return reduced;
}

/**
 * A showroom drawn in CSS 3D: perspective floor, lit back wall, side arches and
 * pedestals. Approved saree photos stand on the pedestals and rotate every few
 * seconds; the wall and floor light take on the colour of the saree in front.
 */
export function ShowroomHero({ items }: { items: ProductCard[] }) {
  const router = useRouter();
  const slides = items.filter((p) => p.image);
  const n = slides.length;
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false); // user pressed pause
  const [held, setHeld] = useState(false); // hover or keyboard focus inside
  const [announce, setAnnounce] = useState(false); // only announce user-driven changes
  const reduced = usePrefersReducedMotion();
  const pointerX = useRef<number | null>(null);

  const go = useCallback((delta: number, byUser = true) => {
    if (!n) return;
    setAnnounce(byUser);
    setActive((a) => (a + delta + n) % n);
  }, [n]);

  const playing = n > 1 && !paused && !held && !reduced;
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      if (document.visibilityState === "visible") go(1, false);
    }, AUTOPLAY_MS);
    return () => clearInterval(t);
  }, [playing, go]);

  const current = slides[active];
  const tone = current?.primary_color?.hex ?? FALLBACK_TONE;
  // Deep colours are darkened into a rich wall; pale ones (ivory, cream) are warmed
  // with bronze so the wall never turns a muddy grey.
  const wall = isLight(tone) ? `color-mix(in oklab, ${tone} 45%, #8a6438)` : `color-mix(in oklab, ${tone} 52%, #1a0507)`;

  return (
    <section
      aria-roledescription="carousel"
      aria-label="Showroom: featured sarees"
      className="relative isolate h-[100svh] min-h-[600px] overflow-hidden bg-[#efe2cf] text-ink lg:max-h-[1000px]"
      style={{ ["--tone" as string]: tone }}
      onFocus={() => setHeld(true)}
      onBlur={(e) => !e.currentTarget.contains(e.relatedTarget as Node) && setHeld(false)}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
    >
      <Room wall={wall} />

      {/* Sarees on pedestals */}
      <div
        className="absolute inset-x-0 bottom-[8%] top-[24%] touch-pan-y select-none [--step:56vw] [--w:52vw] [perspective:1400px] [perspective-origin:50%_30%] sm:bottom-[10%] sm:[--step:30vw] sm:[--w:26vw] lg:top-[20%] lg:[--step:min(21vw,330px)] lg:[--w:min(18vw,280px)]"
        onPointerDown={(e) => (pointerX.current = e.clientX)}
        onPointerUp={(e) => {
          if (pointerX.current === null) return;
          const dx = e.clientX - pointerX.current;
          pointerX.current = null;
          if (Math.abs(dx) > SWIPE_PX) go(dx < 0 ? 1 : -1);
        }}
      >
        <div
          className="relative mx-auto h-full w-full [transform-style:preserve-3d]"
          onMouseEnter={() => setHeld(true)}
          onMouseLeave={() => setHeld(false)}
        >
          {slides.map((p, i) => {
            const d = n > 1 ? offset(i, active, n) : 0;
            const ad = Math.abs(d);
            const visible = ad <= 1;
            return (
              <div
                key={p.id}
                role="group"
                aria-roledescription="slide"
                aria-label={`${i + 1} of ${n}: ${p.name}`}
                aria-hidden={d !== 0}
                className="absolute bottom-0 left-1/2 w-[var(--w)] transition-[transform,opacity,filter] duration-700 ease-[cubic-bezier(.4,0,.2,1)] motion-reduce:transition-none"
                style={{
                  transform: `translateX(calc(-50% + ${d} * var(--step))) translateZ(${-ad * 260}px) rotateY(${d * -16}deg)`,
                  opacity: visible ? 1 : 0,
                  filter: ad ? "saturate(.85) brightness(.92)" : "none",
                  zIndex: 10 - ad,
                  pointerEvents: visible ? "auto" : "none",
                }}
              >
                <Link
                  href={`/sarees/${p.slug}`}
                  tabIndex={d === 0 ? 0 : -1}
                  draggable={false}
                  onClick={(e) => {
                    if (d !== 0) {
                      e.preventDefault();
                      go(d);
                    }
                  }}
                  className="group block outline-none"
                  aria-label={d === 0 ? `View ${p.name}` : undefined}
                >
                  <Display p={p} eager={ad <= 1} />
                </Link>
                <Pedestal />
              </div>
            );
          })}
        </div>
      </div>

      {/* Caption: heading for the page, then the saree in front */}
      <div className="pointer-events-none absolute inset-x-0 top-[calc(4.5rem+env(safe-area-inset-top))] z-20 px-4 sm:top-24 lg:inset-x-auto lg:left-[max(1rem,calc((100vw-80rem)/2+1rem))] lg:top-[24%] lg:w-[15rem] lg:px-0">
        <div
          onMouseEnter={() => setHeld(true)}
          onMouseLeave={() => setHeld(false)}
          className="pointer-events-auto mx-auto max-w-md rounded-2xl bg-[#fdf9f3]/80 p-4 text-center shadow-lg ring-1 ring-zari/40 backdrop-blur-md lg:p-5 lg:text-left">
          <h1 className="text-[1.35rem] leading-tight text-rani-dark sm:text-2xl">Handwoven sarees, straight from the loom</h1>
          {current ? (
            <div aria-live={announce ? "polite" : "off"} className="mt-2 border-t border-zari/40 pt-2">
              <p className="text-sm text-muted">
                {current.category?.name}
                {current.material ? `, ${current.material.name}` : ""}
              </p>
              <p className="font-semibold leading-snug">{current.name}</p>
              <p className="text-lg font-semibold text-rani">{money(current.price)}</p>
            </div>
          ) : (
            <p className="mt-2 text-muted">New sarees appear here as soon as they&rsquo;re published.</p>
          )}
          <div className="mt-3 hidden gap-2 lg:flex">
            {current && (
              <button
                type="button"
                onClick={() => router.push(`/sarees/${current.slug}`)}
                className="whitespace-nowrap rounded-md bg-rani px-3 py-2 text-sm font-semibold text-white hover:bg-rani-dark"
              >
                View saree
              </button>
            )}
            <Link href="/sarees" className="whitespace-nowrap rounded-md border border-rani/40 px-3 py-2 text-sm font-semibold text-rani hover:border-rani">
              All sarees
            </Link>
          </div>
        </div>
      </div>

      {/* Controls */}
      {n > 1 && (
        <>
          <Arrow dir={-1} onClick={() => go(-1)} />
          <Arrow dir={1} onClick={() => go(1)} />
          <div className="absolute inset-x-0 bottom-3 z-20 flex items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => setPaused((v) => !v)}
              className="grid h-9 w-9 place-items-center rounded-full bg-ink/55 text-white ring-1 ring-zari/60 backdrop-blur hover:bg-ink/75"
              aria-label={paused ? "Play showroom" : "Pause showroom"}
            >
              {paused || reduced ? (
                <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden="true"><path fill="currentColor" d="M8 5v14l11-7z" /></svg>
              ) : (
                <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden="true"><path fill="currentColor" d="M7 5h4v14H7zM13 5h4v14h-4z" /></svg>
              )}
            </button>
            <ol className="flex items-center gap-1.5" aria-label="Choose a saree">
              {slides.map((p, i) => (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => go(offset(i, active, n))}
                    aria-label={`Show ${p.name}`}
                    aria-current={i === active}
                    className={`block h-2 rounded-full transition-all ${i === active ? "w-6 bg-zari" : "w-2 bg-ink/35 hover:bg-ink/60"}`}
                  />
                </li>
              ))}
            </ol>
          </div>
        </>
      )}
    </section>
  );
}

/** The saree as it stands on display: photo in a gilded arch, lit from above. */
function Display({ p, eager }: { p: ProductCard; eager: boolean }) {
  const src = mediaUrl(p.image?.url);
  return (
    <div className="relative mx-auto w-full">
      <div className="arch relative aspect-[3/4] bg-mist shadow-[0_30px_50px_-20px_rgba(42,11,14,.55)] ring-[3px] ring-zari">
        {src && (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={src}
            alt={p.image?.alt_text ?? p.name}
            loading={eager ? "eager" : "lazy"}
            draggable={false}
            className="h-full w-full object-cover transition duration-700 group-hover:scale-[1.03]"
          />
        )}
        {p.image?.is_ai && (
          <span className="absolute bottom-2 left-1/2 -translate-x-1/2 rounded bg-ink/85 px-2 py-0.5 text-[11px] text-white">AI model preview</span>
        )}
      </div>
      {/* gilded finial on top of the arch */}
      <span aria-hidden="true" className="absolute -top-3 left-1/2 h-3 w-3 -translate-x-1/2 rotate-45 bg-zari shadow" />
    </div>
  );
}

function Pedestal() {
  return (
    <div aria-hidden="true" className="relative mx-auto -mt-1 w-[118%] -translate-x-[7.6%]">
      <div className="h-4 rounded-[50%] bg-[radial-gradient(ellipse_at_50%_40%,#fffaf2,#e7d9c4_70%)] shadow-[0_0_18px_4px_color-mix(in_oklab,var(--tone)_35%,transparent)] transition-shadow duration-1000 sm:h-6" />
      <div className="-mt-2 h-4 rounded-b-[50%] bg-gradient-to-b from-[#efe3d1] to-[#cdb999] sm:-mt-3 sm:h-6" />
      <div className="mx-auto -mt-1 h-3 w-[85%] rounded-[50%] bg-ink/25 blur-md" />
    </div>
  );
}

function Arrow({ dir, onClick }: { dir: -1 | 1; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={dir < 0 ? "Previous saree" : "Next saree"}
      className={`absolute top-[55%] z-20 grid h-11 w-11 -translate-y-1/2 place-items-center rounded-full bg-ink/40 text-zari-light ring-1 ring-zari/70 backdrop-blur transition hover:scale-105 hover:bg-ink/60 sm:h-14 sm:w-14 ${dir < 0 ? "left-3 sm:left-6" : "right-3 sm:right-6"}`}
    >
      <svg viewBox="0 0 24 24" className="h-5 w-5" aria-hidden="true">
        <path d={dir < 0 ? "M15 5l-7 7 7 7" : "M9 5l7 7-7 7"} fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  );
}

/** The room itself: drawn shapes and light only, no photographs. */
function Room({ wall }: { wall: string }) {
  return (
    <div aria-hidden="true" className="absolute inset-0 [perspective:900px] [perspective-origin:50%_38%]">
      {/* ceiling with cove lighting */}
      <div className="absolute inset-x-0 top-0 h-[12%] bg-gradient-to-b from-[#e9d8bf] to-[#f6ead8]" />
      <div className="absolute inset-x-[12%] top-[11.5%] h-1 rounded-full bg-[#fff4dc] shadow-[0_0_30px_10px_rgba(255,226,170,.7)]" />
      {Array.from({ length: 7 }, (_, i) => (
        <span key={i} className="absolute top-[5%] h-1.5 w-1.5 rounded-full bg-white shadow-[0_0_14px_6px_rgba(255,232,190,.9)]" style={{ left: `${14 + i * 12}%` }} />
      ))}

      {/* side walls with arched niches */}
      <SideWall side="left" />
      <SideWall side="right" />

      {/* back wall: takes the colour of the saree in front */}
      <div
        className="absolute inset-x-[8%] top-[12%] bottom-[34%] border-[6px] border-[#cfae63] shadow-[inset_0_0_60px_rgba(0,0,0,.45),0_0_40px_rgba(255,214,150,.45)] transition-[background-color] duration-1000 sm:inset-x-[20%] lg:inset-x-[24%]"
        style={{ backgroundColor: wall }}
      >
        <div className="absolute inset-0 opacity-25 [background-image:repeating-linear-gradient(45deg,rgba(255,220,160,.25)_0_1px,transparent_1px_22px),repeating-linear-gradient(-45deg,rgba(255,220,160,.25)_0_1px,transparent_1px_22px)]" />
        <div className="absolute inset-x-[16%] bottom-0 top-[10%] rounded-t-full border-2 border-[#e7cc8f]/60 bg-[radial-gradient(ellipse_at_50%_18%,rgba(255,226,170,.45),transparent_62%)]" />
        <div className="absolute left-1/2 top-[14%] h-12 w-12 -translate-x-1/2 rotate-45 border-2 border-[#e7cc8f]/70" />
      </div>
      {/* skirting under the wall */}
      <div className="absolute inset-x-0 bottom-[33%] h-[1.2%] bg-gradient-to-b from-[#d9c3a0] to-[#c4aa82]" />

      {/* marble floor, tilted in 3D */}
      <div
        className="absolute -inset-x-[30%] bottom-[-18%] h-[52%] origin-top [transform:rotateX(68deg)]"
        style={{
          background:
            "radial-gradient(ellipse at 50% 0%, color-mix(in oklab, var(--tone) 30%, transparent), transparent 55%)," +
            "repeating-linear-gradient(90deg, rgba(120,92,60,.12) 0 2px, transparent 2px 160px)," +
            "repeating-linear-gradient(0deg, rgba(120,92,60,.12) 0 2px, transparent 2px 160px)," +
            "linear-gradient(#f4ebdd, #e6d6bd)",
        }}
      />
      {/* light falling on the centre pedestal */}
      <div className="absolute left-1/2 top-[10%] h-[85%] w-[70%] -translate-x-1/2 bg-[radial-gradient(ellipse_at_50%_0%,rgba(255,240,210,.55),transparent_60%)] sm:w-[40%]" />
    </div>
  );
}

function SideWall({ side }: { side: "left" | "right" }) {
  const left = side === "left";
  return (
    <div
      className={`absolute top-0 bottom-[33%] w-[8%] sm:w-[20%] lg:w-[24%] ${left ? "left-0" : "right-0"}`}
      style={{
        clipPath: left ? "polygon(0 0, 100% 12%, 100% 100%, 0 112%)" : "polygon(0 12%, 100% 0, 100% 112%, 0 100%)",
        background: `linear-gradient(${left ? "90deg" : "270deg"}, #e3cfb0, #f5e9d6)`,
      }}
    >
      <div className={`absolute inset-y-[18%] hidden gap-[10%] sm:flex ${left ? "left-[10%] right-[12%]" : "left-[12%] right-[10%]"}`}>
        {[0, 1].map((k) => (
          <div key={k} className="relative flex-1 rounded-t-full border-2 border-[#cfae63]/70 bg-[linear-gradient(#f9efe0,#ead9bf)] shadow-[inset_0_10px_30px_rgba(160,120,60,.25)]">
            <span className="absolute left-1/2 top-[22%] h-6 w-1 -translate-x-1/2 rounded bg-[#fff1cf] shadow-[0_0_18px_8px_rgba(255,220,150,.8)]" />
            <span className="absolute inset-x-[12%] bottom-[18%] h-1 rounded bg-[#cfae63]/80" />
          </div>
        ))}
      </div>
    </div>
  );
}
