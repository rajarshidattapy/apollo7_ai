"use client";

import { motion, useReducedMotion, useInView } from "framer-motion";
import Image from "next/image";
import { useEffect, useRef, useState } from "react";

const HARNESS = [
  {
    id: "HRN",
    title: "Harness agents",
    line: "Specialist evaluators attach to each cut: continuity, audio, pacing, identity.",
    status: "Attached",
  },
  {
    id: "LIT",
    title: "Litmus gates",
    line: "Binary pass / hold checks before a scene can leave the arena.",
    status: "Gate open",
  },
  {
    id: "BNC",
    title: "Benchmarks",
    line: "Scored rubrics for casting lock, frame DNA, and export readiness.",
    status: "Scored",
  },
] as const;

const LITMUS = [
  { label: "Casting continuity", pass: true },
  { label: "Wet coat DNA match", pass: true },
  { label: "Audio bed sync", pass: true },
  { label: "Export frame lock", pass: false },
];

const BENCH = [
  { label: "Identity lock", score: 0.94 },
  { label: "Scene DNA", score: 0.91 },
  { label: "Director confidence", score: 0.88 },
];

const easeOut = [0.22, 1, 0.36, 1] as const;

function ScoreBar({
  score,
  delay,
  reduce,
  active,
}: {
  score: number;
  delay: number;
  reduce: boolean | null;
  active: boolean;
}) {
  return (
    <div className="mt-2 h-[3px] w-full overflow-hidden bg-arena-parchment/15">
      <motion.div
        className="h-full bg-arena-sun"
        initial={{ width: 0 }}
        animate={active ? { width: `${score * 100}%` } : { width: 0 }}
        transition={{
          duration: reduce ? 0 : 1.1,
          delay: reduce ? 0 : delay,
          ease: easeOut,
        }}
      />
    </div>
  );
}

function LitmusRow({
  label,
  pass,
  index,
  reduce,
  active,
}: {
  label: string;
  pass: boolean;
  index: number;
  reduce: boolean | null;
  active: boolean;
}) {
  return (
    <motion.li
      className="flex items-center justify-between gap-4 border-b border-arena-parchment/10 py-3 last:border-b-0"
      initial={reduce ? false : { opacity: 0, x: -12 }}
      animate={active ? { opacity: 1, x: 0 } : undefined}
      transition={{
        duration: reduce ? 0 : 0.45,
        delay: reduce ? 0 : 0.15 + index * 0.12,
        ease: easeOut,
      }}
    >
      <span className="font-arena-sans text-[13px] font-light tracking-wide text-arena-parchment/80">
        {label}
      </span>
      <motion.span
        className={`font-arena-mono text-[10px] uppercase tracking-[0.18em] ${
          pass ? "text-arena-sun" : "text-arena-parchment/40"
        }`}
        animate={
          reduce || !active
            ? undefined
            : pass
              ? { opacity: [0.45, 1, 0.45] }
              : { opacity: 0.5 }
        }
        transition={
          pass && !reduce
            ? { duration: 2.4, repeat: Infinity, ease: "easeInOut", delay: index * 0.2 }
            : undefined
        }
      >
        {pass ? "Pass" : "Hold"}
      </motion.span>
    </motion.li>
  );
}

export function HarnessShowcase() {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.25 });
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (reduce || !inView) return;
    const id = window.setInterval(() => {
      setCycle((c) => (c + 1) % 3);
    }, 2800);
    return () => window.clearInterval(id);
  }, [reduce, inView]);

  return (
    <section
      id="harness"
      ref={ref}
      className="relative overflow-hidden bg-arena-charcoal px-6 py-24 text-arena-parchment md:px-14 md:py-28 lg:px-20"
    >
      {/* Colonnade atmosphere */}
      <motion.div
        className="pointer-events-none absolute inset-0"
        aria-hidden
        initial={reduce ? false : { opacity: 0, scale: 1.04 }}
        animate={inView ? { opacity: 1, scale: 1 } : undefined}
        transition={{ duration: reduce ? 0 : 1.2, ease: easeOut }}
      >
        <Image
          src="/marketing/harness-colonnade.png"
          alt=""
          fill
          className="scale-[4.5] object-cover object-[50%_50%] opacity-[0.38]"
          sizes="100vw"
        />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_45%,rgba(20,18,16,0.2)_0%,rgba(20,18,16,0.72)_68%,rgba(20,18,16,0.92)_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(20,18,16,0.5)_0%,rgba(20,18,16,0.18)_40%,rgba(20,18,16,0.5)_100%)]" />
      </motion.div>

      {/* Ambient pulse nodes */}
      <div className="pointer-events-none absolute inset-0 z-[1]" aria-hidden>
        {[
          ["12%", "22%"],
          ["78%", "18%"],
          ["88%", "70%"],
          ["18%", "75%"],
        ].map(([left, top], i) => (
          <motion.span
            key={i}
            className="absolute h-1.5 w-1.5 rounded-full bg-arena-sun"
            style={{ left, top }}
            animate={
              reduce
                ? undefined
                : {
                    scale: [1, 1.8, 1],
                    opacity: [0.25, 0.9, 0.25],
                  }
            }
            transition={{
              duration: 3 + i * 0.4,
              repeat: Infinity,
              ease: "easeInOut",
              delay: i * 0.35,
            }}
          />
        ))}
      </div>

      <div className="relative z-10 mx-auto max-w-[1100px]">
        <motion.div
          className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between"
          initial={reduce ? false : { y: 24 }}
          animate={inView ? { y: 0 } : undefined}
          transition={{ duration: reduce ? 0 : 0.65, ease: easeOut }}
        >
          <div>
            <p className="font-arena-sans text-[11px] font-semibold uppercase tracking-[0.28em] text-arena-sun">
              Harness Evaluation
            </p>
            <h2 className="mt-4 font-arena-display text-[2.75rem] font-semibold leading-[1.05] tracking-[-0.02em] text-arena-parchment md:text-5xl">
              Litmus before the cut.
            </h2>
          </div>
          <p className="max-w-sm text-[13px] font-normal leading-relaxed text-arena-parchment/60 md:text-right">
            Harness agents run litmus tests and benchmarks so the Director only
            advances work that earns the arena.
          </p>
        </motion.div>

        {/* Feature strip */}
        <ul className="mt-14 grid gap-px bg-arena-line-dark md:grid-cols-3">
          {HARNESS.map((item, i) => {
            const live = cycle === i;
            return (
              <motion.li
                key={item.id}
                className="relative bg-arena-ink px-5 py-8 md:px-6"
                initial={reduce ? false : { y: 20 }}
                animate={inView ? { y: 0 } : undefined}
                transition={{
                  duration: reduce ? 0 : 0.55,
                  delay: reduce ? 0 : 0.08 * i,
                  ease: easeOut,
                }}
              >
                {!reduce && (
                  <motion.span
                    className="absolute inset-x-0 top-0 h-px bg-arena-sun"
                    animate={{ opacity: live ? 1 : 0.15, scaleX: live ? 1 : 0.4 }}
                    transition={{ duration: 0.45 }}
                    style={{ originX: 0 }}
                  />
                )}
                <div className="flex items-baseline justify-between gap-3">
                  <span className="font-arena-mono text-[10px] font-medium uppercase tracking-[0.2em] text-arena-sun">
                    {item.id}
                  </span>
                  <motion.span
                    className="font-arena-mono text-[9px] font-medium uppercase tracking-[0.16em] text-arena-parchment/45"
                    animate={
                      reduce
                        ? undefined
                        : live
                          ? { opacity: [0.4, 1, 0.4] }
                          : { opacity: 0.45 }
                    }
                    transition={
                      live
                        ? { duration: 1.6, repeat: Infinity, ease: "easeInOut" }
                        : undefined
                    }
                  >
                    {live ? "Running" : item.status}
                  </motion.span>
                </div>
                <p className="mt-5 font-arena-display text-2xl font-semibold tracking-[-0.02em] text-arena-parchment md:text-[1.75rem]">
                  {item.title}
                </p>
                <p className="mt-3 text-[13px] font-normal leading-relaxed text-arena-parchment/60">
                  {item.line}
                </p>
              </motion.li>
            );
          })}
        </ul>

        {/* Live panels */}
        <div className="mt-px grid gap-px bg-arena-line-dark lg:grid-cols-2">
          <div className="bg-arena-ink px-5 py-8 md:px-8">
            <p className="font-arena-sans text-[11px] font-semibold uppercase tracking-[0.24em] text-arena-sun">
              Litmus stream
            </p>
            <ul className="mt-4">
              {LITMUS.map((row, i) => (
                <LitmusRow
                  key={row.label}
                  {...row}
                  index={i}
                  reduce={reduce}
                  active={inView}
                />
              ))}
            </ul>
          </div>

          <div className="bg-arena-ink px-5 py-8 md:px-8">
            <p className="font-arena-sans text-[11px] font-semibold uppercase tracking-[0.24em] text-arena-sun">
              Benchmark board
            </p>
            <ul className="mt-6 space-y-6">
              {BENCH.map((row, i) => (
                <li key={row.label}>
                  <div className="flex items-baseline justify-between gap-4">
                    <span className="font-arena-display text-xl font-semibold tracking-[-0.02em] text-arena-parchment">
                      {row.label}
                    </span>
                    <motion.span
                      className="font-arena-mono text-[12px] font-medium text-arena-sun"
                      initial={reduce ? false : { opacity: 0 }}
                      animate={inView ? { opacity: 1 } : undefined}
                      transition={{
                        delay: reduce ? 0 : 0.4 + i * 0.15,
                      }}
                    >
                      {row.score.toFixed(2)}
                    </motion.span>
                  </div>
                  <ScoreBar
                    score={row.score}
                    delay={0.25 + i * 0.15}
                    reduce={reduce}
                    active={inView}
                  />
                </li>
              ))}
            </ul>
            <motion.p
              className="mt-8 font-arena-mono text-[9px] uppercase tracking-[0.18em] text-arena-parchment/35"
              animate={
                reduce || !inView
                  ? undefined
                  : { opacity: [0.35, 0.7, 0.35] }
              }
              transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
            >
              Synthetic readout  harness cohort active
            </motion.p>
          </div>
        </div>
      </div>
    </section>
  );
}
