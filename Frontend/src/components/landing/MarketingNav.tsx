"use client";

import { animate, useReducedMotion } from "framer-motion";

const NAV = [
  { href: "#agenda", label: "Agenda" },
  { href: "#director", label: "Director" },
  { href: "#cohorts", label: "Cohorts" },
  { href: "#harness", label: "Harness" },
  { href: "#formats", label: "Formats" },
] as const;

const easeOut = [0.22, 1, 0.36, 1] as const;

function scrollToHash(hash: string, reduce: boolean | null) {
  const id = hash.replace(/^#/, "");
  const el = document.getElementById(id);
  if (!el) return;

  const top = el.getBoundingClientRect().top + window.scrollY;

  if (reduce) {
    window.scrollTo(0, top);
    history.pushState(null, "", hash);
    return;
  }

  animate(window.scrollY, top, {
    duration: 1.1,
    ease: easeOut,
    onUpdate: (latest) => window.scrollTo(0, latest),
    onComplete: () => history.pushState(null, "", hash),
  });
}

export function MarketingNav() {
  const reduce = useReducedMotion();

  return (
    <nav className="hidden items-center gap-7 lg:flex" aria-label="Page sections">
      {NAV.map((item) => (
        <a
          key={item.href}
          href={item.href}
          onClick={(e) => {
            e.preventDefault();
            scrollToHash(item.href, reduce);
          }}
          className="group relative font-arena-sans text-[11px] font-normal uppercase tracking-[0.2em] text-arena-parchment/60 transition hover:text-arena-parchment"
        >
          {item.label}
          <span
            className="absolute -bottom-2 left-1/2 h-1 w-1 -translate-x-1/2 rounded-full bg-arena-sun opacity-0 transition group-hover:opacity-100"
            aria-hidden
          />
        </a>
      ))}
    </nav>
  );
}
