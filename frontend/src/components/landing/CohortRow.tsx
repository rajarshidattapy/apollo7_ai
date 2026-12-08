"use client";

import { motion, type Variants } from "framer-motion";
import { useCallback, useState } from "react";

type CohortRowProps = {
  id: string;
  name: string;
  role: string;
  blurb: string;
  image: string;
  variants?: Variants;
};

const CARD_W = 352;
const CARD_PAD = 16;
const CURSOR_GAP = 14;

export function CohortRow({
  id,
  name,
  role,
  blurb,
  image,
  variants,
}: CohortRowProps) {
  const [open, setOpen] = useState(false);
  const [pos, setPos] = useState({ x: 0, y: 0 });

  const placeAt = useCallback((clientX: number, clientY: number) => {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let x = clientX + CURSOR_GAP;
    let y = clientY + CURSOR_GAP;

    if (x + CARD_W > vw - CARD_PAD) {
      x = clientX - CARD_W - CURSOR_GAP;
    }
    if (x < CARD_PAD) x = CARD_PAD;

    const estimatedH = 180;
    if (y + estimatedH > vh - CARD_PAD) {
      y = clientY - estimatedH - CURSOR_GAP;
    }
    if (y < CARD_PAD) y = CARD_PAD;

    setPos({ x, y });
  }, []);

  const onEnter = (e: React.MouseEvent) => {
    placeAt(e.clientX, e.clientY);
    setOpen(true);
  };

  const onMove = (e: React.MouseEvent) => {
    placeAt(e.clientX, e.clientY);
  };

  const onLeave = () => setOpen(false);

  return (
    <motion.li
      variants={variants}
      className={`relative z-10 ${open ? "z-50" : ""}`}
      onMouseEnter={onEnter}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
    >
      <button
        type="button"
        className="grid w-full cursor-default grid-cols-[3.5rem_1fr] items-baseline gap-4 px-4 py-4 text-left text-arena-ink transition-colors hover:bg-arena-charcoal/[0.04] focus-visible:bg-arena-charcoal/[0.06] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-arena-sun md:grid-cols-[4.5rem_1fr_14rem] md:px-6"
        aria-describedby={open ? `cohort-card-${id}` : undefined}
        onFocus={(e) => {
          const rect = e.currentTarget.getBoundingClientRect();
          placeAt(rect.left + 48, rect.top + rect.height / 2);
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
      >
        <span className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.14em] text-arena-sun">
          {id}
        </span>
        <span className="font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-ink md:text-[1.85rem]">
          {name}
        </span>
        <span className="col-span-2 text-[13px] font-light tracking-wide text-arena-sepia md:col-span-1 md:text-right">
          {role}
        </span>
      </button>

      {open && (
        <div
          id={`cohort-card-${id}`}
          role="tooltip"
          className="pointer-events-none fixed z-[60] w-[min(22rem,calc(100vw-2rem))] overflow-hidden border border-black shadow-[0_16px_40px_rgba(20,18,16,0.28)]"
          style={{ left: pos.x, top: pos.y, backgroundColor: "#e8a05a" }}
        >
          <div
            aria-hidden
            className="absolute inset-0 bg-cover bg-center"
            style={{ backgroundImage: `url(${image})`, opacity: 0.5 }}
          />
          <div
            aria-hidden
            className="absolute inset-0"
            style={{ backgroundColor: "rgba(212, 114, 42, 0.4)" }}
          />
          <div className="relative p-5">
            <p className="font-arena-sans text-[10px] uppercase tracking-[0.2em] text-[#2a1c12]/60">
              {id}  {role}
            </p>
            <p className="mt-2 font-arena-display text-xl tracking-[-0.02em] text-[#141210]">
              {name}
            </p>
            <p className="mt-3 text-[13px] font-light leading-relaxed text-[#1c140e]/85">
              {blurb}
            </p>
          </div>
        </div>
      )}
    </motion.li>
  );
}
