"use client";

import { motion, useReducedMotion } from "framer-motion";

const easeOut = [0.22, 1, 0.36, 1] as const;

/** Orange node that replaces agenda Roman numerals */
export function AgendaActDot({ index }: { index: number }) {
  const reduce = useReducedMotion();

  return (
    <span className="relative mt-1.5 flex h-10 w-10 items-center justify-center">
      {!reduce && (
        <motion.span
          className="absolute inset-0 rounded-full border border-[#d4722a]"
          initial={{ opacity: 0, scale: 0.6 }}
          whileInView={{
            opacity: [0.45, 0, 0.45],
            scale: [1, 1.85, 1],
          }}
          viewport={{ once: true, amount: 0.6 }}
          transition={{
            duration: 2.6,
            delay: 0.55 + index * 0.2,
            repeat: Infinity,
            ease: "easeInOut",
          }}
        />
      )}
      <motion.span
        className="relative z-[1] block h-3 w-3 rounded-full bg-[#d4722a] shadow-[0_0_12px_rgba(212,114,42,0.55)]"
        initial={reduce ? false : { scale: 0, opacity: 0 }}
        whileInView={{ scale: 1, opacity: 1 }}
        viewport={{ once: true, amount: 0.6 }}
        transition={{
          duration: reduce ? 0 : 0.45,
          delay: reduce ? 0 : 0.2 + index * 0.18,
          ease: easeOut,
        }}
      />
    </span>
  );
}
