"use client";

/**
 * THESIS: A Colosseum briefing deck for judges — one full-bleed slide at a time,
 * refusing SaaS pitch-card grids for parchment/charcoal arena stages.
 * OWN-WORLD: charcoal #141210, parchment #e8d9a8, sun #d4722a; Cormorant /
 * DM Sans / Azeret Mono; hard corners, Roman numerals, sun blocks.
 * STORY: Judges grasp the problem (fragmented generators), believe the solution
 * (Director-led OS), and open the live demo.
 * FIRST VIEWPORT: night title — Apollo7 + one line; footer progress + keys.
 * FORM: Arena conference dossier as fullscreen PPT (established world).
 */

import Image from "next/image";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import {
  AnimatePresence,
  motion,
  useReducedMotion,
  type Variants,
} from "framer-motion";

const AGENTS = [
  ["DIR", "Director", "Arena magister"],
  ["STO", "Story", "Screenplay spine"],
  ["CAS", "Casting", "Identity lock"],
  ["VIS", "Visual", "Frame cohort"],
  ["AUD", "Audio", "Sonic legion"],
  ["ASM", "Assembly", "Final cut"],
] as const;

const DEMO_STOPS = [
  {
    roman: "I",
    title: "Landing",
    href: "/",
    line: "Colosseum entry: brand, Director manifesto, agent agenda.",
  },
  {
    roman: "II",
    title: "Projects",
    href: "/projects",
    line: "Create a production from story, script, or voice.",
  },
  {
    roman: "III",
    title: "Production",
    href: "/production",
    line: "Living workflow canvas: agents under Director lock.",
  },
  {
    roman: "IV",
    title: "Dashboard",
    href: "/dashboard",
    line: "Genome, confidence, and what the arena is thinking.",
  },
] as const;

type SlideTone = "night" | "day" | "sun";

type Slide = {
  id: string;
  roman: string;
  tone: SlideTone;
  render: () => ReactNode;
};

function Mark() {
  return (
    <span
      aria-hidden
      className="grid h-7 w-7 shrink-0 grid-cols-2 grid-rows-2 overflow-hidden"
    >
      <span className="bg-arena-sun" />
      <span className="bg-arena-parchment-deep" />
      <span className="bg-arena-charcoal" />
      <span className="bg-arena-sepia" />
    </span>
  );
}

export function JudgesDeck() {
  const reduce = useReducedMotion();
  const [index, setIndex] = useState(0);

  const slides: Slide[] = [
    {
      id: "title",
      roman: "0",
      tone: "night",
      render: () => (
        <div className="relative flex h-full flex-col justify-end overflow-hidden px-8 pb-28 pt-16 md:px-16 md:pb-32 lg:px-24">
          <Image
            src="/marketing/colosseum-hero.png"
            alt=""
            fill
            priority
            className="object-cover object-[70%_25%] opacity-45"
            sizes="100vw"
          />
          <div
            aria-hidden
            className="absolute inset-0 bg-gradient-to-t from-arena-charcoal via-arena-charcoal/75 to-arena-charcoal/40"
          />
          <div className="relative z-10 max-w-4xl">
            <p className="font-arena-sans text-[11px] uppercase tracking-[0.32em] text-arena-sun">
              Colosseum Arena / Judges briefing
            </p>
            <h1 className="mt-6 font-arena-display text-[clamp(4rem,12vw,7.5rem)] font-medium leading-[0.88] tracking-[-0.03em] text-arena-parchment">
              Apollo7
            </h1>
            <p className="mt-5 font-arena-display text-[1.5rem] font-medium tracking-[-0.02em] text-arena-sun md:text-[2rem]">
              Intelligence, staged.
            </p>
            <p className="mt-6 max-w-xl text-base font-light leading-[1.7] text-arena-parchment/70 md:text-lg">
              A cinematic operating system where an AI Director orchestrates
              specialist agents: problem, solution, and live demo.
            </p>
          </div>
        </div>
      ),
    },
    {
      id: "problem",
      roman: "I",
      tone: "day",
      render: () => (
        <div className="flex h-full flex-col justify-center px-8 py-20 md:px-16 lg:px-24">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun-deep">
            Problem
          </p>
          <h2 className="mt-5 max-w-4xl font-arena-display text-[clamp(2.25rem,5.5vw,4.25rem)] font-medium leading-[1.05] tracking-[-0.02em] text-arena-ink">
            Stories deserve a production, not a pile of disconnected AI tools.
          </h2>
          <div className="mt-10 grid max-w-5xl gap-x-10 gap-y-8 border-t border-arena-ink/20 pt-10 sm:grid-cols-2">
            {[
              {
                t: "Fragmented stack",
                d: "Script here, image there, voice elsewhere: no shared memory, no continuity, no cut.",
              },
              {
                t: "Chat as control",
                d: "Creators drown in raw model chrome instead of supervising craft decisions.",
              },
              {
                t: "No Director",
                d: "Generators spit frames. They do not score confidence, delegate specialists, or earn the final export.",
              },
              {
                t: "Genre blind spots",
                d: "Each audience needs a different beat map. Tools rarely detect genre or wire it into the storyline, so tone and pacing miss the user base.",
              },
            ].map((item) => (
              <div key={item.t}>
                <p className="font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-ink">
                  {item.t}
                </p>
                <p className="mt-3 text-[15px] font-light leading-[1.7] text-arena-muted">
                  {item.d}
                </p>
              </div>
            ))}
          </div>
        </div>
      ),
    },
    {
      id: "stakes",
      roman: "II",
      tone: "night",
      render: () => (
        <div className="grid h-full lg:grid-cols-12">
          <div className="flex flex-col justify-center px-8 py-16 md:px-14 lg:col-span-7 lg:px-20">
            <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun">
              The gap
            </p>
            <h2 className="mt-5 font-arena-display text-[clamp(2rem,4.5vw,3.5rem)] font-medium leading-[1.1] tracking-[-0.02em] text-arena-parchment">
              An AI video generator is not a studio.
            </h2>
            <ul className="mt-10 space-y-5 text-[15px] font-light leading-[1.7] text-arena-parchment/70 md:text-base">
              <li className="border-l border-arena-sun pl-5">
                No character DNA across scenes: faces drift, voices break.
              </li>
              <li className="border-l border-arena-sun pl-5">
                No review loop: weak shots ship or the whole run restarts.
              </li>
              <li className="border-l border-arena-sun pl-5">
                No transparent reasoning: creators cannot trust or steer the cut.
              </li>
            </ul>
          </div>
          <div className="relative hidden min-h-[240px] overflow-hidden border-t border-arena-line-dark lg:col-span-5 lg:block lg:border-l lg:border-t-0">
            <Image
              src="/marketing/clearance-gates-orange.png"
              alt=""
              fill
              className="object-cover object-center opacity-80"
              sizes="42vw"
            />
            <div
              aria-hidden
              className="absolute inset-0 bg-gradient-to-l from-transparent to-arena-charcoal/60"
            />
            <p className="absolute bottom-8 left-8 right-8 font-arena-mono text-[10px] uppercase tracking-[0.2em] text-arena-parchment/50">
              Synthetic / Clearance gates
            </p>
          </div>
        </div>
      ),
    },
    {
      id: "solution",
      roman: "III",
      tone: "sun",
      render: () => (
        <div className="flex h-full flex-col justify-center px-8 py-20 md:px-16 lg:px-24">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-charcoal/55">
            Solution
          </p>
          <h2 className="mt-5 max-w-4xl font-arena-display text-[clamp(2.25rem,5.5vw,4rem)] font-medium leading-[1.08] tracking-[-0.02em] text-arena-parchment">
            A cinematic operating system: Director as magister, agents as cohorts.
          </h2>
          <p className="mt-8 max-w-2xl text-base font-light leading-[1.75] text-arena-charcoal/70 md:text-lg">
            Apollo7 turns a story into Movie, Trailer, Reel, or Podcast through
            specialised agents you supervise. Never a chat log; always
            confidence, delegation, and the next cut.
          </p>
          <p className="mt-10 font-arena-mono text-[11px] uppercase tracking-[0.22em] text-arena-charcoal/50">
            Not a generator / Living neural interface
          </p>
        </div>
      ),
    },
    {
      id: "how",
      roman: "IV",
      tone: "day",
      render: () => (
        <div className="flex h-full flex-col justify-center px-8 py-16 md:px-16 lg:px-24">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun-deep">
            How it works
          </p>
          <h2 className="mt-4 font-arena-display text-[clamp(2rem,4vw,3.25rem)] font-medium tracking-[-0.02em] text-arena-ink">
            Four acts under one sun
          </h2>
          <ol className="mt-10 max-w-4xl">
            {[
              {
                n: "I",
                t: "Story & Screenplay",
                d: "Ingest text, PDF, DOCX, or voice. Story Architect locks beats and scenes.",
              },
              {
                n: "II",
                t: "Casting & Generation",
                d: "Identity plates, visual frames, and audio beds enter production under Director brief.",
              },
              {
                n: "III",
                t: "Review & Export",
                d: "Confidence scores the cut. Selective regeneration. Assembly opens the gate.",
              },
              {
                n: "IV",
                t: "Direction Review & Audience",
                d: "Detect genre, map it to the storyline, and lock tone for each user base before the Director clears the cut.",
              },
            ].map((act, i, arr) => (
              <li
                key={act.n}
                className={`grid gap-2 border-arena-ink/15 py-5 md:grid-cols-[4.5rem_1fr] md:gap-10 ${
                  i < arr.length - 1 ? "border-b" : ""
                }`}
              >
                <span className="font-arena-mono text-sm tracking-[0.12em] text-arena-sun-deep">
                  {act.n}
                </span>
                <div>
                  <p className="font-arena-display text-[1.65rem] font-medium tracking-[-0.02em] text-arena-ink md:text-[1.85rem]">
                    {act.t}
                  </p>
                  <p className="mt-2 text-[15px] font-light leading-relaxed text-arena-muted">
                    {act.d}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      ),
    },
    {
      id: "agents",
      roman: "V",
      tone: "night",
      render: () => (
        <div className="flex h-full flex-col justify-center px-8 py-16 md:px-16 lg:px-24">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun">
            The cohort
          </p>
          <h2 className="mt-4 font-arena-display text-[clamp(2rem,4vw,3.25rem)] font-medium tracking-[-0.02em] text-arena-parchment">
            Specialists. One Director.
          </h2>
          <ul className="mt-12 grid gap-0 border border-arena-line-dark sm:grid-cols-2 lg:grid-cols-3">
            {AGENTS.map(([id, name, role]) => (
              <li
                key={id}
                className="border-b border-r border-arena-line-dark px-6 py-7 last:border-b-0 sm:[&:nth-child(2n)]:border-r-0 lg:[&:nth-child(2n)]:border-r lg:[&:nth-child(3n)]:border-r-0"
              >
                <p className="font-arena-mono text-[10px] uppercase tracking-[0.18em] text-arena-sun">
                  {id}
                </p>
                <p className="mt-3 font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-parchment">
                  {name}
                </p>
                <p className="mt-1 text-sm font-light text-arena-parchment/55">
                  {role}
                </p>
              </li>
            ))}
          </ul>
        </div>
      ),
    },
    {
      id: "demo",
      roman: "VI",
      tone: "day",
      render: () => (
        <div className="flex h-full flex-col justify-center px-8 py-16 md:px-16 lg:px-24">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun-deep">
            Demo
          </p>
          <h2 className="mt-4 font-arena-display text-[clamp(2rem,4vw,3.25rem)] font-medium tracking-[-0.02em] text-arena-ink">
            Walk the arena live
          </h2>
          <p className="mt-5 max-w-xl text-[15px] font-light leading-[1.7] text-arena-muted">
            Open each stop in a new tab. Arrow keys stay on this deck.
          </p>
          <ul className="mt-10 max-w-3xl">
            {DEMO_STOPS.map((stop, i) => (
              <li
                key={stop.href}
                className={`grid items-center gap-3 py-6 md:grid-cols-[3rem_8rem_1fr_auto] md:gap-6 ${
                  i < DEMO_STOPS.length - 1
                    ? "border-b border-arena-ink/15"
                    : ""
                }`}
              >
                <span className="font-arena-mono text-sm text-arena-sun-deep">
                  {stop.roman}
                </span>
                <span className="font-arena-display text-xl font-medium tracking-[-0.02em] text-arena-ink">
                  {stop.title}
                </span>
                <span className="text-sm font-light text-arena-muted md:text-[15px]">
                  {stop.line}
                </span>
                <Link
                  href={stop.href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-flex w-fit items-center gap-2 border border-arena-sun bg-arena-sun px-4 py-2.5 font-arena-sans text-[11px] uppercase tracking-[0.16em] text-white transition hover:border-arena-sun-deep hover:bg-arena-sun-deep md:mt-0"
                >
                  Open
                  <span aria-hidden>→</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      ),
    },
    {
      id: "close",
      roman: "VII",
      tone: "night",
      render: () => (
        <div className="relative flex h-full flex-col justify-center overflow-hidden px-8 py-20 md:px-16 lg:px-24">
          <div
            aria-hidden
            className="arena-sun absolute -right-24 top-1/2 h-[28rem] w-[28rem] -translate-y-1/2 rounded-full bg-arena-sun/25 blur-3xl"
          />
          <div className="relative z-10 max-w-3xl">
            <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-sun">
              Closing
            </p>
            <h2 className="mt-5 font-arena-display text-[clamp(2.5rem,6vw,4.5rem)] font-medium leading-[1.05] tracking-[-0.02em] text-arena-parchment">
              Production earned under a yellow sun.
            </h2>
            <p className="mt-8 max-w-xl text-base font-light leading-[1.75] text-arena-parchment/70 md:text-lg">
              Apollo7 stages intelligence: Director, cohorts, genome, and
              confidence, so a story becomes a finished cut you can trust.
            </p>
            <div className="mt-12 flex flex-wrap gap-4">
              <Link
                href="/projects"
                className="inline-flex items-center gap-2 border border-arena-sun bg-arena-sun px-8 py-3.5 font-arena-sans text-[12px] uppercase tracking-[0.18em] text-white transition hover:border-arena-sun-deep hover:bg-arena-sun-deep"
              >
                Enter the arena
                <span aria-hidden>→</span>
              </Link>
              <Link
                href="/"
                className="inline-flex items-center gap-2 border border-arena-parchment/35 px-8 py-3.5 font-arena-sans text-[12px] uppercase tracking-[0.18em] text-arena-parchment transition hover:border-arena-parchment"
              >
                Landing
              </Link>
            </div>
          </div>
        </div>
      ),
    },
  ];

  const total = slides.length;
  const slide = slides[index]!;
  const atStart = index === 0;
  const atEnd = index === total - 1;

  const go = (dir: -1 | 1) => {
    setIndex((i) => Math.min(total - 1, Math.max(0, i + dir)));
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (
        e.key === "ArrowRight" ||
        e.key === "ArrowDown" ||
        e.key === " " ||
        e.key === "PageDown"
      ) {
        e.preventDefault();
        setIndex((i) => Math.min(total - 1, i + 1));
      } else if (
        e.key === "ArrowLeft" ||
        e.key === "ArrowUp" ||
        e.key === "PageUp"
      ) {
        e.preventDefault();
        setIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Home") {
        e.preventDefault();
        setIndex(0);
      } else if (e.key === "End") {
        e.preventDefault();
        setIndex(total - 1);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [total]);

  const fade: Variants = reduce
    ? { hidden: { opacity: 1 }, show: { opacity: 1 } }
    : {
        hidden: { opacity: 0, y: 18 },
        show: {
          opacity: 1,
          y: 0,
          transition: { duration: 0.45, ease: [0.22, 1, 0.36, 1] },
        },
        exit: {
          opacity: 0,
          y: -12,
          transition: { duration: 0.25, ease: [0.4, 0, 1, 1] },
        },
      };

  const toneClass =
    slide.tone === "day"
      ? "parchment-wash text-arena-ink"
      : slide.tone === "sun"
        ? "bg-arena-sun text-arena-parchment"
        : "bg-arena-charcoal text-arena-parchment";

  const chromeMuted =
    slide.tone === "day"
      ? "text-arena-muted"
      : slide.tone === "sun"
        ? "text-arena-charcoal/55"
        : "text-arena-parchment/45";

  const chromeBorder =
    slide.tone === "day"
      ? "border-arena-ink/15"
      : slide.tone === "sun"
        ? "border-arena-charcoal/20"
        : "border-arena-line-dark";

  return (
    <div
      className={`relative flex h-[100dvh] flex-col overflow-hidden ${toneClass}`}
      role="region"
      aria-roledescription="carousel"
      aria-label="Judges briefing slides"
    >
      <header
        className={`absolute inset-x-0 top-0 z-30 flex items-center justify-between gap-4 px-6 py-5 md:px-10 ${chromeMuted}`}
      >
        <Link
          href="/"
          className="flex items-center gap-3 transition hover:opacity-90"
        >
          <Mark />
          <span className="font-arena-display text-lg font-medium tracking-[-0.02em] text-inherit">
            Apollo7
          </span>
          <span className="hidden font-arena-mono text-[10px] uppercase tracking-[0.2em] sm:inline">
            Arena
          </span>
        </Link>
        <p className="font-arena-mono text-[10px] uppercase tracking-[0.2em]">
          {slide.roman === "0" ? "Title" : `Act ${slide.roman}`}
          <span className="mx-2 opacity-40">/</span>
          {String(index + 1).padStart(2, "0")} / {String(total).padStart(2, "0")}
        </p>
      </header>

      <div className="relative min-h-0 flex-1">
        <AnimatePresence mode="wait">
          <motion.div
            key={slide.id}
            className="absolute inset-0"
            variants={fade}
            initial="hidden"
            animate="show"
            exit="exit"
          >
            {slide.render()}
          </motion.div>
        </AnimatePresence>

        {/* Click zones */}
        <button
          type="button"
          aria-label="Previous slide"
          disabled={atStart}
          onClick={() => go(-1)}
          className="absolute inset-y-0 left-0 z-20 w-[12%] cursor-w-resize bg-transparent disabled:cursor-default disabled:opacity-0"
        />
        <button
          type="button"
          aria-label="Next slide"
          disabled={atEnd}
          onClick={() => go(1)}
          className="absolute inset-y-0 right-0 z-20 w-[18%] cursor-e-resize bg-transparent disabled:cursor-default disabled:opacity-0"
        />
      </div>

      <footer
        className={`absolute inset-x-0 bottom-0 z-30 flex items-center justify-between gap-4 border-t px-6 py-4 md:px-10 ${chromeBorder}`}
      >
        <p className={`font-arena-mono text-[10px] uppercase tracking-[0.18em] ${chromeMuted}`}>
          ← → / Space / Click edges
        </p>
        <div className="flex items-center gap-1.5" role="tablist" aria-label="Slides">
          {slides.map((s, i) => (
            <button
              key={s.id}
              type="button"
              role="tab"
              aria-selected={i === index}
              aria-label={`Go to slide ${i + 1}`}
              onClick={() => setIndex(i)}
              className={`h-1.5 transition-all ${
                i === index
                  ? "w-8 bg-arena-sun"
                  : slide.tone === "day"
                    ? "w-3 bg-arena-ink/25 hover:bg-arena-ink/45"
                    : slide.tone === "sun"
                      ? "w-3 bg-arena-charcoal/25 hover:bg-arena-charcoal/45"
                      : "w-3 bg-arena-parchment/25 hover:bg-arena-parchment/45"
              }`}
            />
          ))}
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => go(-1)}
            disabled={atStart}
            className={`border px-3 py-1.5 font-arena-sans text-[10px] uppercase tracking-[0.16em] transition disabled:opacity-30 ${
              slide.tone === "day"
                ? "border-arena-ink/25 text-arena-ink hover:border-arena-ink"
                : slide.tone === "sun"
                  ? "border-arena-charcoal/30 text-arena-charcoal hover:border-arena-charcoal"
                  : "border-arena-parchment/30 text-arena-parchment hover:border-arena-parchment"
            }`}
          >
            Prev
          </button>
          <button
            type="button"
            onClick={() => go(1)}
            disabled={atEnd}
            className="border border-arena-sun bg-arena-sun px-3 py-1.5 font-arena-sans text-[10px] uppercase tracking-[0.16em] text-white transition hover:border-arena-sun-deep hover:bg-arena-sun-deep disabled:opacity-30"
          >
            Next
          </button>
        </div>
      </footer>
    </div>
  );
}
