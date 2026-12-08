"use client";

/**
 * THESIS: Apollo7 is a Colosseum for intelligence — retro-futurist yellow arena,
 * refusing startup glass/neon for parchment, charcoal, and a burnt-orange sun.
 * OWN-WORLD: parchment #e8d9a8, charcoal #141210, sun #d4722a; Cormorant Garamond /
 * DM Sans / Azeret Mono; Neo Mirai craft accents without split-hero.
 * STORY: Believe Apollo7 stages Director-led production like a classified games;
 * request arena clearance.
 * FIRST VIEWPORT: full-bleed Colosseum; centered stage stack — Cormorant Apollo7,
 * one line, one sentence, sun CTA; bottom/radial scrim; no grids / no left rail.
 * FORM: Colosseum × Neo Mirai yellow (user-pinned); landing-only.
 */

import Image from "next/image";
import Link from "next/link";
import {
  motion,
  useReducedMotion,
  type Variants,
} from "framer-motion";
import { AgendaActDot } from "@/components/landing/AgendaConstellation";
import { CohortRow } from "@/components/landing/CohortRow";
import { HarnessShowcase } from "@/components/landing/HarnessShowcase";

const DAYS = [
  {
    day: "I",
    title: "Story & Screenplay",
    line: "Narrative ephemeris under Director lock.",
  },
  {
    day: "II",
    title: "Casting & Generation",
    line: "Identity plates and scene DNA enter the arena.",
  },
  {
    day: "III",
    title: "Review & Export",
    line: "Confidence earns the cut: Movie, Trailer, Reel, Podcast.",
  },
];

const AGENTS = [
  [
    "DIR",
    "Director",
    "Arena magister",
    "Supervises every cut. Scores confidence, delegates cohorts, and never exposes a raw chat log.",
    "/marketing/cohort-dir.jpg",
  ],
  [
    "STO",
    "Story Architect",
    "Script survey",
    "Structures the narrative into scenes, beats, and locks so production has a spine to follow.",
    "/marketing/cohort-sto.jpg",
  ],
  [
    "CAS",
    "Casting",
    "Identity lock",
    "Builds identity plates and keeps character DNA continuous from scene to scene.",
    "/marketing/cohort-cas.jpg",
  ],
  [
    "VIS",
    "Visual",
    "Frame cohort",
    "Generates and refines frames under Director brief: look, light, and continuity of the image.",
    "/marketing/cohort-vis.jpg",
  ],
  [
    "AUD",
    "Audio",
    "Sonic legion",
    "Scores dialogue, narration, beds, and sync so sound earns the same lock as picture.",
    "/marketing/cohort-aud.jpg",
  ],
  [
    "ASM",
    "Assembly",
    "Final cut",
    "Compiles approved scenes into Movie, Trailer, Reel, or Podcast when the gate opens.",
    "/marketing/cohort-asm.jpg",
  ],
] as const;

const FORMATS = [
  {
    title: "Movie",
    tag: "XVI∶IX",
    note: "Theatrical spine",
    image: "/marketing/format-movie.png",
  },
  {
    title: "Trailer",
    tag: "HOOK",
    note: "Timed beats",
    image: "/marketing/format-trailer.png",
  },
  {
    title: "Reel",
    tag: "IX∶XVI",
    note: "Vertical survey",
    image: "/marketing/format-reel.png",
  },
  {
    title: "Podcast",
    tag: "AUDIO",
    note: "Chaptered voice",
    image: "/marketing/format-podcast.png",
  },
] as const;

const easeOut = [0.22, 1, 0.36, 1] as const;

function useMotionVariants(reduce: boolean | null) {
  const fadeUp: Variants = {
    hidden: reduce ? { opacity: 1, y: 0 } : { opacity: 0, y: 28 },
    show: {
      opacity: 1,
      y: 0,
      transition: { duration: reduce ? 0 : 0.7, ease: easeOut },
    },
  };

  const fade: Variants = {
    hidden: reduce ? { opacity: 1 } : { opacity: 0 },
    show: {
      opacity: 1,
      transition: { duration: reduce ? 0 : 0.55, ease: easeOut },
    },
  };

  const stagger: Variants = {
    hidden: {},
    show: {
      transition: {
        staggerChildren: reduce ? 0 : 0.1,
        delayChildren: reduce ? 0 : 0.05,
      },
    },
  };

  const rise: Variants = {
    hidden: reduce ? { y: 0 } : { y: 28 },
    show: {
      y: 0,
      transition: { duration: reduce ? 0 : 0.65, ease: easeOut },
    },
  };

  const lineReveal: Variants = {
    hidden: reduce ? { x: 0 } : { x: -20 },
    show: {
      x: 0,
      transition: { duration: reduce ? 0 : 0.55, ease: easeOut },
    },
  };

  return { fadeUp, fade, stagger, rise, lineReveal };
}

export function ArenaLanding() {
  const reduce = useReducedMotion();
  const { fadeUp, fade, stagger, rise, lineReveal } = useMotionVariants(reduce);

  return (
    <div className="relative flex flex-1 flex-col font-arena-sans text-arena-ink">
      {/* —— Hero (full-bleed, centered stage) —— */}
      <section className="relative min-h-[100svh] overflow-hidden bg-arena-charcoal">
        <motion.div
          className="absolute inset-0"
          initial={reduce ? false : { scale: 1.06, opacity: 0.85 }}
          animate={{ scale: 1, opacity: 1 }}
          transition={{ duration: reduce ? 0 : 1.45, ease: easeOut }}
        >
          <Image
            src="/marketing/colosseum-hero.png"
            alt=""
            fill
            priority
            className="object-cover object-[52%_28%]"
            sizes="100vw"
          />
        </motion.div>
        {/* Stage scrim — keep sun/arena readable, lift type in the center */}
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_42%,rgba(20,18,16,0.28)_0%,rgba(20,18,16,0.55)_48%,rgba(20,18,16,0.88)_100%)]" />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(20,18,16,0.55)_0%,rgba(20,18,16,0.15)_38%,rgba(20,18,16,0.35)_58%,rgba(20,18,16,0.92)_100%)]" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_50%_22%,rgba(212,114,42,0.22),transparent_42%)]" />

        <motion.div
          className="relative z-10 flex min-h-[100svh] flex-col items-center justify-center px-6 pb-20 pt-28 text-center md:px-10"
          variants={stagger}
          initial="hidden"
          animate="show"
        >
          <div className="flex w-full max-w-3xl flex-col items-center">
            <motion.p
              variants={fade}
              className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.32em] text-arena-sun"
            >
              Arena Intelligence
            </motion.p>

            <motion.h1
              variants={fadeUp}
              className="mt-6 font-arena-display text-[clamp(4.25rem,14vw,8.5rem)] font-medium leading-[0.88] tracking-[-0.03em] text-arena-parchment"
            >
              Apollo7
            </motion.h1>

            <motion.p
              variants={fadeUp}
              className="mt-6 font-arena-display text-[1.65rem] font-medium tracking-[-0.02em] text-arena-sun md:text-[2rem]"
            >
              Intelligence, staged.
            </motion.p>

            <motion.p
              variants={fadeUp}
              className="mt-5 max-w-2xl text-base font-light leading-[1.75] text-arena-parchment/75 md:text-lg"
            >
              An AI Director runs a crew of specialist agents through your story,
              so every scene is reviewed, scored, and earned before it makes the cut.
            </motion.p>

            <motion.div variants={fadeUp} className="mt-11">
              <motion.div
                whileHover={reduce ? undefined : { y: -2 }}
                whileTap={reduce ? undefined : { scale: 0.98 }}
                className="inline-block"
              >
                <Link
                  href="/projects"
                  className="inline-flex items-center gap-3 border border-[#d4722a] bg-[#d4722a] px-10 py-3.5 font-arena-sans text-[12px] font-normal uppercase tracking-[0.18em] text-white transition hover:border-[#a8521c] hover:bg-[#a8521c] hover:text-white"
                >
                  Enter the arena
                  <span aria-hidden>→</span>
                </Link>
              </motion.div>
            </motion.div>
          </div>

          <motion.div
            variants={fade}
            className="absolute bottom-8 left-0 right-0 flex flex-wrap items-center justify-center gap-x-8 gap-y-2 px-6 font-arena-mono text-[10px] uppercase tracking-[0.2em] text-arena-parchment/40"
          >
            <span>Lat 41°53′N  Long 12°29′E</span>
            <span className="hidden h-px w-8 bg-arena-parchment/25 sm:block" aria-hidden />
            <span>Synthetic vista</span>
          </motion.div>
        </motion.div>
      </section>

      {/* —— Agenda dossier —— */}
      <section
        id="agenda"
        className="parchment-wash relative grid border-y border-arena-line-light text-arena-ink lg:grid-cols-12"
      >
        <motion.div
          className="relative z-10 flex flex-col overflow-hidden border-b border-arena-line-dark bg-arena-charcoal text-arena-parchment lg:col-span-4 lg:border-b-0 lg:border-r lg:border-arena-line-dark"
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.2 }}
          variants={rise}
        >
          <div className="px-6 pt-16 lg:px-10 lg:pt-24">
            <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
              Agenda
            </p>
            <h2 className="mt-5 font-arena-display text-[2.75rem] font-medium leading-[1.05] tracking-[-0.02em] text-arena-sun md:text-5xl">
              Three acts of production
            </h2>
            <p className="mt-6 max-w-sm text-[15px] font-light leading-[1.75] text-arena-parchment/65">
              From story intake to export, the genome stays illuminated like
              games under a yellow sun.
            </p>
          </div>
          <div className="relative mt-8 min-h-[280px] flex-1 lg:mt-auto lg:min-h-[320px]">
            <Image
              src="/marketing/philosopher-laptop.png"
              alt=""
              fill
              className="object-contain object-bottom object-right drop-shadow-[0_20px_40px_rgba(0,0,0,0.45)]"
              sizes="(min-width: 1024px) 33vw, 100vw"
            />
          </div>
        </motion.div>
        <motion.ol
          className="relative z-10 lg:col-span-8 text-arena-ink"
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.15 }}
          variants={stagger}
        >
          {DAYS.map((d, i) => (
            <motion.li
              key={d.day}
              variants={lineReveal}
              className="grid gap-3 border-b border-black px-6 py-10 last:border-b-0 md:grid-cols-[4rem_1fr] md:gap-8 md:px-12 md:py-12"
            >
              <AgendaActDot index={i} />
              <div>
                <p className="font-arena-display text-[1.75rem] font-medium leading-tight tracking-[-0.02em] text-arena-ink md:text-[2.15rem]">
                  {d.title}
                </p>
                <p className="mt-2 text-[13px] font-light leading-relaxed tracking-wide text-arena-sepia">
                  {d.line}
                </p>
              </div>
            </motion.li>
          ))}
        </motion.ol>
      </section>

      {/* —— Manifesto (solid sun block × vista) —— */}
      <section
        id="director"
        className="grid overflow-hidden lg:grid-cols-12"
      >
        <motion.div
          className="relative flex flex-col justify-end bg-arena-sun px-6 py-20 text-arena-parchment md:px-12 md:py-28 lg:col-span-5 lg:px-14 lg:py-32"
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.3 }}
          variants={rise}
        >
          <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-charcoal/55">
            Manifesto AI Director
          </p>
          <h2 className="mt-6 font-arena-display text-[clamp(2rem,4.5vw,3.35rem)] font-medium leading-[1.12] tracking-[-0.02em] text-arena-parchment">
            We believe production is something the Director and you design
            together.
          </h2>
          <p className="mt-8 max-w-sm text-[15px] font-light leading-[1.7] text-arena-charcoal/70">
            You supervise the arena, never a chat log. Confidence, delegation,
            and the next cut stay in plain sight.
          </p>
        </motion.div>

        <div className="relative min-h-[340px] overflow-hidden bg-arena-charcoal lg:col-span-7 lg:min-h-full">
          <Image
            src="/marketing/colosseum-hero.png"
            alt=""
            fill
            className="object-cover object-[70%_30%]"
            sizes="(min-width: 1024px) 58vw, 100vw"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-arena-charcoal/45 via-transparent to-transparent" />
          <motion.div
            className="absolute bottom-8 left-8 right-8 border border-arena-parchment/25 bg-arena-charcoal/55 p-5 shadow-[0_8px_40px_rgba(0,0,0,0.35)] backdrop-blur-xl md:max-w-md"
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.4 }}
            variants={fadeUp}
          >
            <p className="font-arena-display text-xl font-medium leading-snug tracking-[-0.015em] text-arena-parchment md:text-2xl">
              Holding Scene IV for casting continuity, wet coat DNA must match
              Scene III lock.
            </p>
            <dl className="mt-5 space-y-2 font-arena-sans text-[11px] font-normal uppercase tracking-[0.14em] text-arena-parchment/65">
              <div className="flex justify-between gap-4 border-t border-arena-parchment/15 pt-2">
                <dt className="text-arena-sun">Confidence</dt>
                <dd className="text-arena-sun">0.91</dd>
              </div>
              <div className="flex justify-between gap-4 border-t border-arena-parchment/15 pt-2">
                <dt className="text-arena-sun">Delegated</dt>
                <dd>Casting cohort</dd>
              </div>
            </dl>
          </motion.div>
        </div>
      </section>

      {/* —— Cohorts —— */}
      <section
        id="cohorts"
        className="parchment-wash border-y border-arena-line-light px-6 py-24 text-arena-ink md:px-14 md:py-28 lg:px-20"
      >
        <div className="mx-auto max-w-[1100px]">
          <motion.div
            className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between"
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            variants={rise}
          >
            <div>
              <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
                Cohorts
              </p>
              <h2 className="mt-4 font-arena-display text-[2.75rem] font-medium leading-[1.05] tracking-[-0.02em] text-arena-ink md:text-5xl">
                Agents under one sun
              </h2>
            </div>
            <p className="max-w-xs text-[13px] font-light leading-relaxed text-arena-sepia md:text-right">
              Nodes light when work moves. The Director remains primary.
            </p>
          </motion.div>
          <motion.ul
            className="mt-12 divide-y divide-black border border-black"
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.1 }}
            variants={stagger}
          >
            {AGENTS.map(([id, name, role, blurb, image]) => (
              <CohortRow
                key={id}
                id={id}
                name={name}
                role={role}
                blurb={blurb}
                image={image}
                variants={lineReveal}
              />
            ))}
          </motion.ul>
        </div>
      </section>

      <HarnessShowcase />

      {/* —— Installations / formats —— */}
      <section
        id="formats"
        className="parchment-wash border-y border-arena-line-light px-6 py-24 text-arena-ink md:px-14 md:py-28 lg:px-20"
      >
        <div className="mx-auto max-w-[1100px]">
          <motion.div
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.4 }}
            variants={fadeUp}
          >
            <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
              Installations Formats
            </p>
            <h2 className="mt-4 font-arena-display text-[2.75rem] font-medium leading-[1.05] tracking-[-0.02em] text-arena-ink md:text-5xl">
              Cut for the frame you need
            </h2>
          </motion.div>
          <motion.ul
            className="mt-12 grid gap-8 sm:grid-cols-2 lg:grid-cols-4 lg:gap-6"
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            variants={stagger}
          >
            {FORMATS.map((item) => (
              <motion.li
                key={item.title}
                variants={fadeUp}
                whileHover={
                  reduce
                    ? undefined
                    : { y: -4, transition: { duration: 0.25 } }
                }
                className="flex flex-col"
              >
                <p className="font-arena-sans text-[10px] font-normal uppercase tracking-[0.2em] text-arena-ink/55">
                  {item.tag}
                </p>
                <div className="relative mt-4 aspect-square w-full overflow-hidden bg-arena-parchment-deep/30">
                  <Image
                    src={item.image}
                    alt=""
                    fill
                    className="object-cover"
                    sizes="(min-width: 1024px) 22vw, (min-width: 640px) 45vw, 90vw"
                  />
                </div>
                <div className="mt-5">
                  <p className="font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-ink">
                    {item.title}
                  </p>
                  <p className="mt-1 text-[13px] font-light tracking-wide text-arena-sepia">
                    {item.note}
                  </p>
                </div>
              </motion.li>
            ))}
          </motion.ul>
        </div>
      </section>

      {/* —— Closing —— */}
      <section className="grid lg:grid-cols-12">
        <div className="relative min-h-[420px] overflow-hidden px-6 py-24 text-arena-parchment md:px-14 md:py-32 lg:col-span-8 lg:px-20">
          <Image
            src="/marketing/clearance-gates-orange.png"
            alt=""
            fill
            className="object-cover object-center"
            sizes="(min-width: 1024px) 66vw, 100vw"
          />
          <div className="absolute inset-0 bg-[linear-gradient(105deg,rgba(20,18,16,0.72)_0%,rgba(164,72,24,0.45)_55%,rgba(20,18,16,0.35)_100%)]" />
          <motion.div
            className="relative z-10 max-w-[640px]"
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            variants={stagger}
          >
            <motion.p
              variants={rise}
              className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-parchment/80"
            >
              Clearance
            </motion.p>
            <motion.h2
              variants={rise}
              className="mt-5 font-arena-display text-[clamp(2.75rem,7vw,4.75rem)] font-medium leading-[0.95] tracking-[-0.03em] text-arena-parchment"
            >
              Open the gates.
            </motion.h2>
            <motion.p
              variants={rise}
              className="mt-6 max-w-md text-base font-light leading-[1.75] text-arena-parchment/75"
            >
              Feed a story. Watch the cohorts move. Approve the cut when the sun
              is high enough.
            </motion.p>
            <motion.div variants={rise} className="mt-10">
              <Link
                href="/projects"
                className="inline-flex border border-arena-parchment/55 px-8 py-3.5 font-arena-sans text-[13px] font-normal tracking-wide text-arena-parchment transition hover:border-arena-parchment hover:bg-arena-parchment/10"
              >
                Feed a story
              </Link>
            </motion.div>
          </motion.div>
        </div>

        <motion.div
          className="flex min-h-[280px] flex-col items-center justify-center bg-arena-charcoal px-8 py-16 text-center lg:col-span-4 lg:min-h-full"
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.35 }}
          variants={rise}
        >
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.28em] text-arena-parchment/55">
            Clearance
          </p>
          <p className="mt-4 font-arena-display text-3xl font-medium tracking-[-0.02em] text-arena-parchment md:text-4xl">
            Enter the arena
          </p>
          <Link
            href="/projects"
            className="mt-10 inline-flex h-28 w-28 items-center justify-center rounded-full border border-arena-parchment/35 font-arena-sans text-[10px] font-normal uppercase tracking-[0.16em] text-arena-parchment transition hover:border-arena-sun hover:bg-arena-sun hover:text-white"
          >
            Go →
          </Link>
        </motion.div>
      </section>

      <footer className="flex flex-col items-start justify-between gap-4 border-t border-arena-line-dark bg-arena-charcoal px-6 py-10 md:flex-row md:items-center md:px-14 lg:px-20">
        <div>
          <p className="font-arena-display text-3xl font-medium tracking-[-0.02em] text-arena-parchment">
            Apollo7
          </p>
          <p className="mt-1 font-arena-sans text-[11px] font-normal tracking-wide text-arena-sun">
            Retro Futurist
          </p>
        </div>
        <p className="font-arena-sans text-[12px] font-light tracking-wide text-arena-muted">
          Director + cohorts  Not a generator
        </p>
        <Link
          href="/projects"
          className="font-arena-sans text-[13px] font-normal tracking-wide text-arena-sun"
        >
          Projects
        </Link>
      </footer>
    </div>
  );
}
