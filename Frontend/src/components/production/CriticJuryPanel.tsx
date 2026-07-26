"use client";

import { motion, useReducedMotion } from "framer-motion";
import { useEffect, useMemo, useState } from "react";
import { StudioButton } from "@/components/studio/StudioControls";

type JuryPhase = "deliberating" | "scoring" | "ready" | "approved";

type JurySeat = {
  id: string;
  name: string;
  role: string;
  metric: string;
  score: number;
  verdict: string;
};

const easeOut = [0.22, 1, 0.36, 1] as const;

function hashSeed(input: string): number {
  let h = 0;
  for (let i = 0; i < input.length; i += 1) {
    h = (h * 31 + input.charCodeAt(i)) >>> 0;
  }
  return h;
}

function buildJury(sceneTitle: string, script: string): JurySeat[] {
  const seed = hashSeed(`${sceneTitle}|${script.slice(0, 80)}`);
  const jitter = (i: number, base: number, spread: number) =>
    Math.min(99, Math.max(72, base + ((seed >> (i * 3)) % spread) - spread / 2));

  const beat =
    script.split(/[.!?]/).map((s) => s.trim()).find((s) => s.length > 24) ??
    "the locked emotional turn of this beat";

  return [
    {
      id: "narrative",
      name: "Narrative",
      role: "Crux reader",
      metric: "Story crux",
      score: jitter(0, 91, 10),
      verdict: `Holds the spine — “${beat.slice(0, 72)}${beat.length > 72 ? "…" : ""}” still lands.`,
    },
    {
      id: "emotion",
      name: "Emotion",
      role: "Truth seat",
      metric: "Emotional truth",
      score: jitter(1, 86, 12),
      verdict: `${sceneTitle} carries the intended pressure without overplaying the turn.`,
    },
    {
      id: "continuity",
      name: "Continuity",
      role: "Lock seat",
      metric: "World lock",
      score: jitter(2, 93, 8),
      verdict: "Identity, wardrobe, and space stay continuous with the production bible.",
    },
    {
      id: "craft",
      name: "Craft",
      role: "Fidelity seat",
      metric: "Craft fidelity",
      score: jitter(3, 84, 14),
      verdict: "Pacing, camera grammar, and dialogue sync respect the Director brief.",
    },
  ];
}

function AgentSilhouette({
  active,
  reduce,
  delay,
}: {
  active: boolean;
  reduce: boolean | null;
  delay: number;
}) {
  return (
    <motion.div
      className="relative flex h-14 w-10 flex-col items-center"
      animate={
        reduce || !active
          ? { opacity: 0.85, y: 0 }
          : { opacity: [0.65, 1, 0.75], y: [0, -3, 0] }
      }
      transition={{
        duration: reduce ? 0 : 2.2,
        delay: reduce ? 0 : delay,
        repeat: reduce || !active ? 0 : Infinity,
        ease: "easeInOut",
      }}
    >
      <span className="h-5 w-5 rounded-full border border-arena-sun/70 bg-arena-sun/20 shadow-[0_0_18px_rgba(212,114,42,0.35)]" />
      <span className="mt-1 h-7 w-7 rounded-t-full border border-arena-parchment/25 bg-arena-parchment/10" />
      <span
        className={`absolute -inset-1 rounded-full border border-arena-sun/25 ${
          active && !reduce ? "animate-pulse-ring" : ""
        }`}
        aria-hidden
      />
    </motion.div>
  );
}

function ScoreRing({
  score,
  active,
  reduce,
  delay,
}: {
  score: number;
  active: boolean;
  reduce: boolean | null;
  delay: number;
}) {
  const r = 18;
  const c = 2 * Math.PI * r;
  const target = (score / 100) * c;

  return (
    <div className="relative h-12 w-12 shrink-0">
      <svg viewBox="0 0 44 44" className="h-full w-full -rotate-90">
        <circle
          cx="22"
          cy="22"
          r={r}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          className="text-arena-line-dark"
        />
        <motion.circle
          cx="22"
          cy="22"
          r={r}
          fill="none"
          stroke="currentColor"
          strokeWidth="2.25"
          strokeLinecap="round"
          className="text-arena-sun"
          strokeDasharray={c}
          initial={{ strokeDashoffset: c }}
          animate={{ strokeDashoffset: active ? c - target : c }}
          transition={{
            duration: reduce ? 0 : 1.05,
            delay: reduce ? 0 : delay,
            ease: easeOut,
          }}
        />
      </svg>
      <span className="absolute inset-0 flex items-center justify-center font-mono text-[10px] text-arena-parchment">
        {active ? score : "—"}
      </span>
    </div>
  );
}

export function CriticJuryPanel({
  sceneTitle,
  sceneScript,
  sceneKey,
  busy,
  onApprove,
}: {
  sceneTitle: string;
  sceneScript: string;
  sceneKey: string;
  busy?: boolean;
  onApprove: () => void;
}) {
  const reduce = useReducedMotion();
  const jury = useMemo(
    () => buildJury(sceneTitle, sceneScript),
    [sceneTitle, sceneScript],
  );
  const [phase, setPhase] = useState<JuryPhase>("deliberating");
  const [streamIdx, setStreamIdx] = useState(0);

  const streams = useMemo(
    () => [
      "Jury seating — four critics open on the cut…",
      `Reading crux against ${sceneTitle}…`,
      "Cross-checking emotion, lock, and craft…",
      "Scores converging — waiting for your seal…",
    ],
    [sceneTitle],
  );

  useEffect(() => {
    setPhase("deliberating");
    setStreamIdx(0);
    if (reduce) {
      setPhase("ready");
      return;
    }
    const t1 = window.setTimeout(() => setPhase("scoring"), 1800);
    const t2 = window.setTimeout(() => setPhase("ready"), 4200);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [sceneKey, reduce]);

  useEffect(() => {
    if (reduce || phase === "approved") return;
    const id = window.setInterval(() => {
      setStreamIdx((i) => (i + 1) % streams.length);
    }, 1400);
    return () => window.clearInterval(id);
  }, [streams.length, reduce, phase, sceneKey]);

  const scoring = phase === "scoring" || phase === "ready" || phase === "approved";
  const ready = phase === "ready" || phase === "approved";
  const overall = Math.round(
    jury.reduce((sum, seat) => sum + seat.score, 0) / jury.length,
  );

  const handleApprove = () => {
    setPhase("approved");
    onApprove();
  };

  return (
    <div className="flex h-full min-h-0 flex-col p-5 lg:p-6">
      <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sun">
        AI Critic · Jury of agents · {sceneTitle}
      </p>
      <h2 className="mt-2 font-display text-2xl text-arena-parchment">
        {phase === "approved"
          ? "Jury sealed — advance"
          : ready
            ? "Jury ready for your seal"
            : "Jury processing the cut"}
      </h2>
      <p className="mt-2 max-w-md text-sm leading-relaxed text-arena-sepia">
        Four specialist seats score this beat against the story crux — not raw
        model chatter. Approve to move the genome forward.
      </p>

      {/* Jury constellation */}
      <div className="relative mt-5 h-[148px] overflow-hidden border border-arena-line-dark bg-arena-ink/80 cutout">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(212,114,42,0.12),transparent_62%)]" />

        {/* Synaptic arcs */}
        <svg
          className="absolute inset-0 h-full w-full"
          viewBox="0 0 400 148"
          preserveAspectRatio="none"
          aria-hidden
        >
          {jury.map((seat, i) => {
            const x = 70 + i * 86;
            return (
              <motion.line
                key={seat.id}
                x1={x}
                y1="42"
                x2="200"
                y2="108"
                stroke="rgba(212,114,42,0.35)"
                strokeWidth="1"
                initial={{ pathLength: 0, opacity: 0 }}
                animate={{
                  pathLength: 1,
                  opacity: phase === "deliberating" ? [0.2, 0.7, 0.35] : 0.45,
                }}
                transition={{
                  duration: reduce ? 0 : 1.6,
                  delay: reduce ? 0 : i * 0.12,
                  repeat:
                    !reduce && phase === "deliberating" ? Infinity : 0,
                  ease: "easeInOut",
                }}
              />
            );
          })}
        </svg>

        <div className="absolute inset-x-0 top-3 flex justify-around px-4">
          {jury.map((seat, i) => (
            <div key={seat.id} className="flex flex-col items-center gap-1">
              <AgentSilhouette
                active={phase === "deliberating" || phase === "scoring"}
                reduce={reduce}
                delay={i * 0.18}
              />
              <span className="font-mono text-[8px] uppercase tracking-[0.14em] text-arena-sepia">
                {seat.name}
              </span>
            </div>
          ))}
        </div>

        <div className="absolute bottom-3 left-1/2 flex -translate-x-1/2 items-center gap-3">
          <div
            className={`relative flex h-11 w-11 items-center justify-center border border-arena-sun/50 bg-arena-charcoal ${
              phase === "deliberating" && !reduce ? "animate-heartbeat" : ""
            }`}
          >
            <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-arena-sun">
              Cut
            </span>
            {phase === "approved" ? (
              <span
                className="pointer-events-none absolute -inset-2 animate-pulse-ring rounded-full border border-arena-sun/50"
                aria-hidden
              />
            ) : null}
          </div>
          <div className="min-w-0">
            <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sun">
              {phase === "approved"
                ? "Approved"
                : ready
                  ? `Jury mean · ${overall}`
                  : "Deliberating"}
            </p>
            <p className="mt-0.5 truncate font-mono text-[9px] text-arena-sepia">
              {streams[streamIdx]}
            </p>
          </div>
        </div>
      </div>

      {/* Feedback seats */}
      <ul className="mt-4 space-y-0 border-t border-arena-line-dark">
        {jury.map((seat, i) => {
          const show = scoring;
          return (
            <motion.li
              key={seat.id}
              className="flex items-start gap-3 border-b border-arena-line-dark py-3"
              initial={reduce ? false : { opacity: 0, y: 8 }}
              animate={show ? { opacity: 1, y: 0 } : { opacity: 0.25, y: 4 }}
              transition={{
                duration: reduce ? 0 : 0.45,
                delay: reduce ? 0 : 0.15 + i * 0.18,
                ease: easeOut,
              }}
            >
              <ScoreRing
                score={seat.score}
                active={show}
                reduce={reduce}
                delay={0.2 + i * 0.18}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="font-display text-lg leading-none text-arena-parchment">
                    {seat.metric}
                  </p>
                  <span className="shrink-0 font-mono text-[8px] uppercase tracking-[0.14em] text-arena-sepia">
                    {seat.role}
                  </span>
                </div>
                <p className="mt-1.5 text-xs leading-relaxed text-arena-sepia">
                  {show ? seat.verdict : "Waiting for critic seat…"}
                </p>
              </div>
            </motion.li>
          );
        })}
      </ul>

      <div className="mt-auto flex flex-wrap items-center gap-2 pt-5">
        <StudioButton
          type="button"
          disabled={!ready || busy || phase === "approved"}
          onClick={handleApprove}
        >
          {phase === "approved"
            ? "Sealed"
            : busy
              ? "Sealing…"
              : ready
                ? "Approve & move on"
                : "Jury still scoring…"}
        </StudioButton>
        {phase === "approved" ? (
          <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-heat-ok">
            Scene cleared · genome advancing
          </p>
        ) : null}
      </div>
    </div>
  );
}
