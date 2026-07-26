"use client";

/**
 * THESIS: Orpheus is a classified Intelligence Observatory — not a startup AI site —
 * refusing neon/purple/glass hero cards for engraved orbital mission documents.
 * OWN-WORLD: void navy + marble paper + brass; Bodoni Moda / Source Sans 3 / Azeret Mono;
 * orbits, coordinates, constellation maps, hard corners.
 * STORY: Visitors understand they supervise Directorial intelligence; believe this is an
 * institution for designing productions; act by requesting studio clearance.
 * FIRST VIEWPORT: left oversized Orpheus + one-line thesis + brass clearance CTA;
 * right full-bleed orbital instrument plane with celestial coordinates.
 * FORM: Intelligence Observatory (Apollo7), user-pinned brand; landing-first staging.
 */

import Link from "next/link";
import { ObservatorySky } from "@/components/landing/ObservatorySky";

const AGENTS = [
  { id: "DIR", name: "Director", role: "Guidance computer", ra: "19h 04m" },
  { id: "STO", name: "Story Architect", role: "Narrative ephemeris", ra: "14h 22m" },
  { id: "CAS", name: "Casting", role: "Identity lock", ra: "05h 41m" },
  { id: "VIS", name: "Visual", role: "Frame survey", ra: "22h 10m" },
  { id: "AUD", name: "Audio", role: "Sonic telemetry", ra: "08h 33m" },
  { id: "LOC", name: "Localization", role: "Language orbits", ra: "11h 55m" },
  { id: "ASM", name: "Assembly", role: "Final cut vector", ra: "02h 18m" },
];

const ORBIT_STAGES = [
  "Story",
  "Screenplay",
  "Planning",
  "Casting",
  "Generation",
  "Review",
  "Export",
];

export function ObservatoryLanding() {
  return (
    <div className="relative flex flex-1 flex-col font-obs-sans text-obs-marble">
      {/* —— Hero: observatory instrument —— */}
      <section className="relative min-h-[100svh] overflow-hidden">
        <ObservatorySky />
        <div className="absolute inset-0 bg-[linear-gradient(105deg,#0a0e14_0%,#0a0e14_42%,rgba(10,14,20,0.55)_58%,transparent_78%)]" />

        <div className="relative z-10 flex min-h-[100svh] flex-col justify-end px-6 pb-16 pt-28 md:justify-center md:px-14 md:pb-24 lg:px-20">
          <div className="max-w-xl">
            <p className="font-obs-mono text-[10px] uppercase tracking-[0.32em] text-obs-brass">
              Apollo7 · Intelligence Observatory
            </p>
            <h1 className="mt-5 font-obs-display text-[clamp(4.5rem,14vw,8.5rem)] leading-[0.85] tracking-[-0.03em] text-obs-marble">
              Orpheus
            </h1>
            <p className="mt-6 max-w-sm text-lg leading-relaxed text-obs-marble/75 md:text-xl">
              A classified observatory where an AI Director designs cinematic
              intelligence — with agents under measured supervision.
            </p>
            <div className="mt-10 flex flex-wrap items-center gap-4">
              <Link
                href="/projects"
                className="inline-flex border border-obs-brass bg-obs-brass px-7 py-3.5 font-obs-mono text-[11px] uppercase tracking-[0.2em] text-obs-void transition hover:bg-obs-brass-bright"
              >
                Request clearance
              </Link>
              <a
                href="#brief"
                className="inline-flex border border-obs-line-dark px-7 py-3.5 font-obs-mono text-[11px] uppercase tracking-[0.2em] text-obs-marble/80 transition hover:border-obs-brass hover:text-obs-brass"
              >
                Read the brief
              </a>
            </div>
            <p className="mt-8 font-obs-mono text-[9px] uppercase tracking-[0.22em] text-obs-coord">
              Mission ORP-OS · Clearance required · No raw model transcript
            </p>
          </div>
        </div>
      </section>

      {/* —— Institutional brief (marble) —— */}
      <section
        id="brief"
        className="marble-grain relative border-y border-obs-line-light px-6 py-24 text-obs-ink md:px-14 md:py-32 lg:px-20"
      >
        <div className="mx-auto grid max-w-[1280px] gap-14 md:grid-cols-12 md:gap-8">
          <div className="md:col-span-4">
            <p className="font-obs-mono text-[10px] uppercase tracking-[0.28em] text-obs-brass">
              Document · 01
            </p>
            <h2 className="mt-4 font-obs-display text-4xl leading-[1.05] tracking-[-0.02em] md:text-5xl">
              Not a generator.
              <br />
              An institution.
            </h2>
          </div>
          <div className="md:col-span-7 md:col-start-6">
            <p className="text-lg leading-relaxed text-obs-ink/90 md:text-xl">
              Orpheus is built like a guidance computer: you observe which
              specialist is drafting, painting, or arguing for a cut. The
              Director never hides behind unfiltered model text — only
              reasoning, confidence, delegated agent, and what happens next.
            </p>
            <p className="mt-6 text-base leading-relaxed text-obs-muted md:text-lg">
              Transparency is instrumentation. Collaboration is craft.
              Continuous review is how the production earns clearance.
            </p>
            <dl className="mt-12 grid gap-6 border-t border-obs-line-light pt-8 sm:grid-cols-3">
              {[
                ["Instrument", "AI Director"],
                ["Constellation", "Specialist agents"],
                ["Deliverable", "Movie · Trailer · Reel · Podcast"],
              ].map(([k, v]) => (
                <div key={k}>
                  <dt className="font-obs-mono text-[9px] uppercase tracking-[0.2em] text-obs-muted">
                    {k}
                  </dt>
                  <dd className="mt-2 font-obs-display text-2xl text-obs-ink">
                    {v}
                  </dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </section>

      {/* —— Orbital genome —— */}
      <section className="border-b border-obs-line-dark bg-obs-navy px-6 py-24 md:px-14 md:py-28 lg:px-20">
        <div className="mx-auto max-w-[1280px]">
          <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="font-obs-mono text-[10px] uppercase tracking-[0.28em] text-obs-brass">
                Ephemeris · Production genome
              </p>
              <h2 className="mt-3 max-w-lg font-obs-display text-4xl text-obs-marble md:text-5xl">
                Stages as orbits — illuminated in sequence.
              </h2>
            </div>
            <p className="max-w-xs font-obs-mono text-[10px] uppercase tracking-[0.18em] text-obs-coord md:text-right">
              Failed scenes interrupt the path until the Director clears them.
            </p>
          </div>

          <div className="relative mt-16 overflow-x-auto">
            <div className="flex min-w-[720px] items-center gap-0">
              {ORBIT_STAGES.map((stage, i) => (
                <div key={stage} className="flex flex-1 items-center">
                  <div className="flex w-full flex-col items-center">
                    <div className="flex h-16 w-16 items-center justify-center border border-obs-brass/60 bg-obs-void">
                      <span className="font-obs-mono text-[10px] text-obs-brass">
                        {String(i + 1).padStart(2, "0")}
                      </span>
                    </div>
                    <p className="mt-3 text-center font-obs-mono text-[10px] uppercase tracking-[0.16em] text-obs-marble">
                      {stage}
                    </p>
                  </div>
                  {i < ORBIT_STAGES.length - 1 ? (
                    <div
                      className="mb-8 h-px flex-1 bg-obs-line-dark"
                      aria-hidden
                    />
                  ) : null}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* —— Director guidance computer —— */}
      <section className="marble-grain border-b border-obs-line-light px-6 py-24 text-obs-ink md:px-14 md:py-32 lg:px-20">
        <div className="mx-auto flex max-w-[1280px] flex-col gap-14 lg:flex-row lg:items-stretch lg:justify-between">
          <div className="max-w-lg">
            <p className="font-obs-mono text-[10px] uppercase tracking-[0.28em] text-obs-brass">
              Guidance computer
            </p>
            <h2 className="mt-3 font-obs-display text-4xl leading-[1.05] md:text-5xl">
              You supervise a lead — never a chat log.
            </h2>
            <p className="mt-6 text-base leading-relaxed text-obs-muted md:text-lg">
              Approve. Regenerate a single strand. Continue. The panel always
              shows task, confidence, and why a change was requested.
            </p>
          </div>

          <div className="w-full max-w-md border border-obs-ink bg-obs-void p-6 text-obs-marble lg:w-[44%]">
            <div className="flex items-center justify-between border-b border-obs-line-dark pb-3">
              <span className="font-obs-mono text-[9px] uppercase tracking-[0.2em] text-obs-brass">
                DGC-07 · Live
              </span>
              <span className="font-obs-mono text-[9px] uppercase tracking-[0.16em] text-obs-coord">
                Conf 0.91
              </span>
            </div>
            <p className="mt-5 font-obs-display text-2xl leading-snug text-obs-marble">
              Holding Scene 04 for casting continuity — wet-coat DNA must match
              Scene 03 lock.
            </p>
            <dl className="mt-8 space-y-3 font-obs-mono text-[10px] uppercase tracking-[0.14em]">
              <div className="flex justify-between gap-4 border-t border-obs-line-dark pt-3">
                <dt className="text-obs-coord">Task</dt>
                <dd className="text-right text-obs-marble">
                  Await casting confirmation
                </dd>
              </div>
              <div className="flex justify-between gap-4 border-t border-obs-line-dark pt-3">
                <dt className="text-obs-coord">Delegated</dt>
                <dd className="text-right text-obs-marble">Casting Agent</dd>
              </div>
              <div className="flex justify-between gap-4 border-t border-obs-line-dark pt-3">
                <dt className="text-obs-coord">Expected</dt>
                <dd className="text-right text-obs-marble">
                  Identity plate locked
                </dd>
              </div>
            </dl>
            <p className="mt-6 font-obs-mono text-[8px] uppercase tracking-[0.18em] text-obs-muted">
              Synthetic readout · illustrative
            </p>
          </div>
        </div>
      </section>

      {/* —— Constellation map —— */}
      <section className="border-b border-obs-line-dark bg-obs-void px-6 py-24 md:px-14 md:py-32 lg:px-20">
        <div className="mx-auto max-w-[1280px]">
          <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="font-obs-mono text-[10px] uppercase tracking-[0.28em] text-obs-brass">
                Star chart · Agents
              </p>
              <h2 className="mt-3 font-obs-display text-4xl text-obs-marble md:text-5xl">
                Specialists plotted under one pulse.
              </h2>
            </div>
            <p className="max-w-xs font-obs-mono text-[10px] uppercase tracking-[0.16em] text-obs-coord md:text-right">
              Nodes illuminate when work moves. The Director remains primary.
            </p>
          </div>

          <ul className="mt-14 divide-y divide-obs-line-dark border border-obs-line-dark">
            {AGENTS.map((a) => (
              <li
                key={a.id}
                className="grid grid-cols-[4.5rem_1fr_auto] items-baseline gap-4 px-4 py-4 md:grid-cols-[5rem_1fr_12rem_8rem] md:px-6"
              >
                <span className="font-obs-mono text-[10px] text-obs-brass">
                  {a.id}
                </span>
                <span className="font-obs-display text-xl text-obs-marble md:text-2xl">
                  {a.name}
                </span>
                <span className="hidden font-obs-mono text-[10px] uppercase tracking-[0.14em] text-obs-muted md:inline">
                  {a.role}
                </span>
                <span className="text-right font-obs-mono text-[10px] text-obs-coord">
                  {a.ra}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* —— Deliverables as museum wall —— */}
      <section className="marble-grain border-b border-obs-line-light px-6 py-24 text-obs-ink md:px-14 md:py-28 lg:px-20">
        <div className="mx-auto max-w-[1280px]">
          <p className="font-obs-mono text-[10px] uppercase tracking-[0.28em] text-obs-brass">
            Catalog · Formats
          </p>
          <h2 className="mt-3 font-obs-display text-4xl md:text-5xl">
            Cut for the frame you need.
          </h2>
          <ul className="mt-12 grid divide-y divide-obs-ink border border-obs-ink sm:grid-cols-2 sm:divide-x lg:grid-cols-4">
            {[
              ["Movie", "16:9 · theatrical spine"],
              ["Trailer", "Hook cut · timed beats"],
              ["Reel", "9:16 · vertical survey"],
              ["Podcast", "Audio primary · chapters"],
            ].map(([title, note], i) => (
              <li key={title} className="px-6 py-10">
                <span className="font-obs-mono text-[10px] text-obs-muted">
                  FIG. {String(i + 1).padStart(2, "0")}
                </span>
                <p className="mt-3 font-obs-display text-3xl">{title}</p>
                <p className="mt-2 font-obs-mono text-[10px] uppercase tracking-[0.14em] text-obs-muted">
                  {note}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* —— Closing clearance —— */}
      <section className="relative px-6 py-28 md:px-14 md:py-36 lg:px-20">
        <div className="absolute inset-x-0 top-0 h-px bg-obs-brass" />
        <div className="mx-auto max-w-[920px]">
          <p className="font-obs-mono text-[10px] uppercase tracking-[0.32em] text-obs-brass">
            Clearance desk
          </p>
          <h2 className="mt-4 font-obs-display text-[clamp(2.75rem,7vw,5rem)] leading-[0.95] text-obs-marble">
            Put the Director on the instruments.
          </h2>
          <p className="mt-6 max-w-md text-base leading-relaxed text-obs-marble/70">
            Feed a story. Watch the constellation move. Approve the cut when
            confidence earns it.
          </p>
          <div className="mt-10 flex flex-wrap gap-4">
            <Link
              href="/projects"
              className="inline-flex border border-obs-brass bg-obs-brass px-8 py-3.5 font-obs-mono text-[11px] uppercase tracking-[0.2em] text-obs-void transition hover:bg-obs-brass-bright"
            >
              Enter the observatory
            </Link>
            <Link
              href="/projects"
              className="inline-flex border border-obs-line-dark px-8 py-3.5 font-obs-mono text-[11px] uppercase tracking-[0.2em] text-obs-marble transition hover:border-obs-brass"
            >
              Feed a story
            </Link>
          </div>
        </div>
      </section>

      <footer className="flex flex-col items-start justify-between gap-4 border-t border-obs-line-dark px-6 py-10 md:flex-row md:items-center md:px-14 lg:px-20">
        <div>
          <p className="font-obs-display text-2xl text-obs-marble">Orpheus</p>
          <p className="mt-1 font-obs-mono text-[9px] uppercase tracking-[0.2em] text-obs-coord">
            Apollo7 · Intelligence Observatory
          </p>
        </div>
        <p className="font-obs-mono text-[9px] uppercase tracking-[0.18em] text-obs-muted">
          Director + agents · Neural instruments · Not a generator
        </p>
        <Link
          href="/projects"
          className="font-obs-mono text-[10px] uppercase tracking-[0.18em] text-obs-brass"
        >
          Projects
        </Link>
      </footer>
    </div>
  );
}
