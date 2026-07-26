"use client";

import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import { NeuralPoster } from "@/components/landing/NeuralPoster";

export function LandingHero() {
  const reduce = useReducedMotion();

  return (
    <div className="relative min-h-[100svh] overflow-hidden">
      <div className="absolute inset-0">
        <NeuralPoster />
        <div className="absolute inset-0 bg-[linear-gradient(100deg,#0a0a0a_0%,#0a0a0a_48%,rgba(10,10,10,0.4)_62%,transparent_78%)]" />
      </div>

      <section className="relative z-10 flex min-h-[100svh] flex-col justify-center px-6 py-28 md:px-14 lg:px-20">
        <div className="max-w-xl">
          <motion.p
            initial={reduce ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.5 }}
            className="font-mono text-[10px] uppercase tracking-[0.28em] text-arena-sun"
          >
            Cinematic operating system
          </motion.p>

          <motion.h1
            initial={reduce ? false : { opacity: 0, y: 28 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.05, ease: [0.22, 1, 0.36, 1] }}
            className="mt-4 font-display text-[clamp(4.75rem,15vw,9.5rem)] leading-[0.82] tracking-[-0.03em] text-paper"
          >
            Orpheus
          </motion.h1>

          <motion.p
            initial={reduce ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.18 }}
            className="mt-7 max-w-sm text-base leading-relaxed text-paper/75 md:text-lg"
          >
            An AI Director. A team of agents. A living neural studio.
          </motion.p>

          <motion.div
            initial={reduce ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, delay: 0.28 }}
            className="mt-10"
          >
            <Link
              href="/projects"
              className="inline-flex items-center gap-3 border border-arena-sun bg-arena-sun px-7 py-3.5 font-mono text-[11px] uppercase tracking-[0.18em] text-paper transition hover:bg-arena-sun-deep"
            >
              Enter the studio
              <span aria-hidden>→</span>
            </Link>
          </motion.div>
        </div>
      </section>
    </div>
  );
}
