"use client";

import { motion, useReducedMotion } from "framer-motion";

/** Quiet constellation — atmosphere only; labels live elsewhere on the page. */
const nodes = [
  { id: "d", cx: 62, cy: 48, r: 7, pulse: true },
  { id: "s", cx: 42, cy: 32, r: 3.2 },
  { id: "v", cx: 80, cy: 30, r: 3.5, active: true },
  { id: "a", cx: 84, cy: 56, r: 3.5, active: true },
  { id: "c", cx: 44, cy: 64, r: 2.8 },
  { id: "m", cx: 66, cy: 72, r: 2.8 },
  { id: "x", cx: 90, cy: 42, r: 2.8 },
];

const edges: [string, string, boolean?][] = [
  ["d", "s"],
  ["d", "v", true],
  ["d", "a", true],
  ["d", "c"],
  ["d", "m"],
  ["d", "x"],
  ["v", "a", true],
];

function pt(id: string) {
  return nodes.find((n) => n.id === id)!;
}

export function NeuralPoster() {
  const reduce = useReducedMotion();

  return (
    <div className="absolute inset-0 overflow-hidden bg-charcoal" aria-hidden>
      <div
        className="absolute inset-0 opacity-[0.08]"
        style={{
          backgroundImage:
            "radial-gradient(circle at 1px 1px, #f2efe9 0.55px, transparent 0)",
          backgroundSize: "16px 16px",
        }}
      />

      <svg
        viewBox="0 0 100 100"
        className="absolute inset-0 h-full w-full translate-x-[12%] opacity-80 md:translate-x-[18%]"
        preserveAspectRatio="xMidYMid slice"
      >
        {edges.map(([from, to, active]) => {
          const a = pt(from);
          const b = pt(to);
          return (
            <line
              key={`${from}-${to}`}
              x1={a.cx}
              y1={a.cy}
              x2={b.cx}
              y2={b.cy}
              stroke={active ? "#d4722a" : "#4a4642"}
              strokeWidth={active ? 0.28 : 0.14}
              opacity={active ? 0.85 : 0.55}
            />
          );
        })}

        {nodes.map((n, i) => (
          <g key={n.id}>
            {n.pulse && !reduce ? (
              <motion.circle
                cx={n.cx}
                cy={n.cy}
                r={n.r}
                fill="none"
                stroke="#d4722a"
                strokeWidth={0.25}
                animate={{ scale: [1, 2.1], opacity: [0.4, 0] }}
                transition={{ duration: 2.8, repeat: Infinity }}
                style={{ transformOrigin: `${n.cx}px ${n.cy}px` }}
              />
            ) : null}
            <motion.circle
              cx={n.cx}
              cy={n.cy}
              r={n.r}
              fill={n.pulse || n.active ? "#d4722a" : "#c8c4bc"}
              initial={reduce ? false : { opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.15 + i * 0.04 }}
            />
          </g>
        ))}
      </svg>
    </div>
  );
}
