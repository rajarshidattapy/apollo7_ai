"use client";

import Link from "next/link";
import { LandingHero } from "@/components/landing/LandingHero";
import { GenomeStrip } from "@/components/landing/GenomeStrip";
import { ThinkingSample } from "@/components/landing/ThinkingSample";
import { AgentRoster } from "@/components/landing/AgentRoster";

export default function LandingPage() {
  return (
    <div className="relative flex flex-1 flex-col">
      <LandingHero />

      {/* —— Manifesto —— */}
      <section
        id="manifesto"
        className="relative border-b border-line px-6 py-28 md:px-14 md:py-36 lg:px-20"
      >
        <div className="mx-auto grid max-w-[1400px] gap-12 md:grid-cols-12 md:gap-6">
          <div className="md:col-span-4">
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
              Not a generator
            </p>
            <h2 className="mt-4 font-display text-4xl leading-[1.05] text-paper md:text-5xl">
              A studio that thinks in public.
            </h2>
          </div>
          <div className="md:col-span-7 md:col-start-6">
            <p className="text-lg leading-relaxed text-paper/85 md:text-xl">
              Orpheus is built so you can watch intelligence at work — who is
              drafting, who is painting, who is arguing for a cut — instead of
              waiting on a black box. The Director never hides behind raw model
              text. You get reasoning, confidence, the delegated agent, and what
              should happen next.
            </p>
            <p className="mt-6 text-base leading-relaxed text-muted md:text-lg">
              Transparency is the product. Collaboration is the craft. Continuous
              review is how the film gets better.
            </p>
          </div>
        </div>
      </section>

      {/* —— Genome (real sequence) —— */}
      <section className="border-b border-line bg-charcoal py-20 md:py-28">
        <div className="px-6 md:px-14 lg:px-20">
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
            Production genome
          </p>
          <h2 className="mt-3 max-w-xl font-display text-4xl text-paper md:text-5xl">
            From story to export — stages stay illuminated.
          </h2>
          <p className="mt-4 max-w-lg text-sm text-muted md:text-base">
            Every completed stage locks on. Failed scenes interrupt the strip
            until the Director clears them.
          </p>
        </div>
        <div className="mt-12">
          <GenomeStrip />
        </div>
      </section>

      {/* —— Director —— */}
      <section className="border-b border-line px-6 py-28 md:px-14 md:py-36 lg:px-20">
        <div className="mx-auto flex max-w-[1400px] flex-col gap-16 lg:flex-row lg:items-end lg:justify-between">
          <div className="max-w-xl">
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
              AI Director
            </p>
            <h2 className="mt-3 font-display text-4xl leading-[1.05] text-paper md:text-6xl">
              You supervise a lead — not a chat log.
            </h2>
            <p className="mt-6 text-base leading-relaxed text-muted md:text-lg">
              Approve. Regenerate a single strand. Continue. The Director panel
              always shows the current task, confidence, and why a change was
              requested — never an unfiltered model dump.
            </p>
          </div>
          <div className="w-full max-w-lg lg:w-[42%]">
            <ThinkingSample />
          </div>
        </div>
      </section>

      {/* —— Agents —— */}
      <section className="border-b border-line bg-ink px-6 py-28 md:px-14 md:py-36 lg:px-20">
        <div className="mx-auto max-w-[1400px]">
          <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
            <div>
              <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
                Agent constellation
              </p>
              <h2 className="mt-3 font-display text-4xl text-paper md:text-5xl">
                Specialists under one pulse.
              </h2>
            </div>
            <p className="max-w-sm text-sm text-muted md:text-right">
              Nodes light when work moves. Edges carry synaptic traffic. The
              Director heartbeat is always larger.
            </p>
          </div>
          <div className="mt-14">
            <AgentRoster />
          </div>
        </div>
      </section>

      {/* —— Studio tease —— */}
      <section className="relative overflow-hidden border-b border-line px-6 py-28 md:px-14 md:py-36 lg:px-20">
        <div className="pointer-events-none absolute -right-20 top-10 font-display text-[clamp(6rem,22vw,14rem)] leading-none text-paper/[0.04]">
          FOCUS
        </div>
        <div className="relative z-10 mx-auto grid max-w-[1400px] gap-12 lg:grid-cols-2 lg:gap-20">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
              Inside the OS
            </p>
            <h2 className="mt-3 font-display text-4xl text-paper md:text-5xl">
              A workflow canvas, not a KPI board.
            </h2>
            <p className="mt-6 text-base leading-relaxed text-muted md:text-lg">
              Compose the production genome on an interactive graph. Select a
              node and the Director lens opens — reasoning, confidence ring,
              delegated agent, expected outcome. Film-strip recent cuts sit in
              the rail. One focal stage. No stacked widgets pretending to be a
              studio.
            </p>
            <Link
              href="/projects"
              className="mt-10 inline-flex border border-line px-5 py-3 font-mono text-[11px] uppercase tracking-[0.18em] text-paper transition hover:border-accent hover:text-accent"
            >
              Open the canvas →
            </Link>
          </div>
          <div className="relative min-h-[280px] border border-line bg-charcoal cutout focus-frame">
            <MiniCanvasPreview />
          </div>
        </div>
      </section>

      {/* —— Outputs —— */}
      <section className="border-b border-line px-6 py-28 md:px-14 md:py-32 lg:px-20">
        <div className="mx-auto max-w-[1400px]">
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
            Deliverables
          </p>
          <h2 className="mt-3 font-display text-4xl text-paper md:text-5xl">
            Cut for the format you need.
          </h2>
          <ul className="mt-12 grid divide-y divide-line border border-line sm:grid-cols-2 sm:divide-x lg:grid-cols-4">
            {["Movie", "Podcast", "Trailer", "Reel"].map((format, i) => (
              <li key={format} className="px-6 py-10 sm:odd:border-line">
                <span className="font-mono text-[10px] text-muted">
                  0{i + 1}
                </span>
                <p className="mt-3 font-display text-3xl text-paper">{format}</p>
                <p className="mt-2 text-sm text-muted">
                  Resolution, ratio, subs, language — configured at export.
                </p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* —— Closing —— */}
      <section className="relative px-6 py-32 md:px-14 md:py-40 lg:px-20">
        <div className="absolute inset-x-0 top-0 h-px bg-accent" />
        <div className="mx-auto max-w-[900px] text-center">
          <p className="font-mono text-[10px] uppercase tracking-[0.28em] text-accent">
            Begin
          </p>
          <h2 className="mt-4 font-display text-[clamp(2.75rem,8vw,5.5rem)] leading-[0.95] text-paper">
            Put the Director on the call.
          </h2>
          <p className="mx-auto mt-6 max-w-md text-base text-muted">
            Upload a story. Watch the constellation move. Approve the cut when
            the score earns it.
          </p>
          <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
            <Link
              href="/projects"
              className="inline-flex border border-accent bg-accent px-8 py-3.5 font-mono text-[11px] uppercase tracking-[0.18em] text-paper transition hover:bg-accent-deep"
            >
              Enter the studio
            </Link>
            <Link
              href="/projects"
              className="inline-flex border border-line px-8 py-3.5 font-mono text-[11px] uppercase tracking-[0.18em] text-paper transition hover:border-paper"
            >
              Feed a story
            </Link>
          </div>
        </div>
      </section>

      <footer className="flex flex-col items-start justify-between gap-4 border-t border-line px-6 py-10 md:flex-row md:items-center md:px-14 lg:px-20">
        <p className="font-display text-xl text-paper">Orpheus</p>
        <p className="font-mono text-[10px] uppercase tracking-[0.18em] text-muted">
          Cinematic OS · Director + agents · Neural interface
        </p>
        <Link
          href="/projects"
          className="font-mono text-[10px] uppercase tracking-[0.18em] text-accent"
        >
          Projects
        </Link>
      </footer>
    </div>
  );
}

function MiniCanvasPreview() {
  return (
    <div className="absolute inset-0 p-6" aria-hidden>
      <svg viewBox="0 0 320 200" className="h-full w-full">
        <line x1="40" y1="100" x2="100" y2="100" stroke="#8a8580" strokeWidth="1" />
        <line x1="100" y1="100" x2="160" y2="60" stroke="#e10600" strokeWidth="1.5" />
        <line x1="100" y1="100" x2="160" y2="140" stroke="#e10600" strokeWidth="1.5" />
        <line x1="160" y1="60" x2="220" y2="100" stroke="#e10600" strokeWidth="1.5" />
        <line x1="160" y1="140" x2="220" y2="100" stroke="#8a8580" strokeWidth="1" />
        <line x1="220" y1="100" x2="280" y2="100" stroke="#8a8580" strokeWidth="1" />
        {[
          [40, 100, "#f2efe9"],
          [100, 100, "#f2efe9"],
          [160, 60, "#e10600"],
          [160, 140, "#e10600"],
          [220, 100, "#e10600"],
          [280, 100, "#f2efe9"],
        ].map(([x, y, fill], i) => (
          <g key={i}>
            <rect
              x={Number(x) - 18}
              y={Number(y) - 12}
              width="36"
              height="24"
              fill="#1a1a1a"
              stroke={String(fill)}
              strokeWidth="1"
            />
          </g>
        ))}
      </svg>
      <p className="absolute bottom-4 left-6 font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
        Live genome preview
      </p>
    </div>
  );
}
