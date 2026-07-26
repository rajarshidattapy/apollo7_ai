"use client";

import { useReducedMotion } from "framer-motion";

/** Full-bleed engraved orbital instrument plane for the observatory hero. */
export function ObservatorySky() {
  const reduce = useReducedMotion();

  return (
    <div className="absolute inset-0 overflow-hidden" aria-hidden>
      <div className="absolute inset-0 bg-obs-void" />
      <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_70%_45%,rgba(139,115,85,0.12),transparent_55%)]" />

      <svg
        viewBox="0 0 1200 800"
        className="absolute inset-0 h-full w-full"
        preserveAspectRatio="xMidYMid slice"
      >
        <g stroke="#2a3344" strokeWidth="0.6" opacity="0.55">
          {Array.from({ length: 24 }).map((_, i) => (
            <line key={`v${i}`} x1={i * 50} y1="0" x2={i * 50} y2="800" />
          ))}
          {Array.from({ length: 16 }).map((_, i) => (
            <line key={`h${i}`} x1="0" y1={i * 50} x2="1200" y2={i * 50} />
          ))}
        </g>

        <g
          transform="translate(780 380)"
          stroke="#5c7a9a"
          strokeWidth="1"
          fill="none"
          opacity="0.85"
        >
          <circle r="8" />
          <line x1="-28" y1="0" x2="-12" y2="0" />
          <line x1="12" y1="0" x2="28" y2="0" />
          <line x1="0" y1="-28" x2="0" y2="-12" />
          <line x1="0" y1="12" x2="0" y2="28" />
        </g>

        <g transform="translate(780 380)">
          <g className={reduce ? undefined : "obs-orbit-a"}>
            <ellipse
              rx="160"
              ry="92"
              fill="none"
              stroke="#8b7355"
              strokeWidth="1"
              opacity="0.55"
            />
            <circle cx="160" cy="0" r="3.5" fill="#ebe6dc" />
          </g>
          <g className={reduce ? undefined : "obs-orbit-b"}>
            <ellipse
              rx="240"
              ry="140"
              fill="none"
              stroke="#5c7a9a"
              strokeWidth="0.8"
              opacity="0.45"
              strokeDasharray="4 6"
            />
            <circle cx="-170" cy="90" r="2.5" fill="#a8906c" />
          </g>
          <g className={reduce ? undefined : "obs-orbit-c"}>
            <ellipse
              rx="320"
              ry="190"
              fill="none"
              stroke="#8b7355"
              strokeWidth="0.7"
              opacity="0.35"
            />
            <circle cx="60" cy="-185" r="4" fill="#ebe6dc" opacity="0.9" />
          </g>

          <circle
            r="48"
            fill="none"
            stroke="#ebe6dc"
            strokeWidth="1"
            opacity="0.35"
          />
          <circle r="6" fill="#8b7355" />
          {[
            [-70, -50],
            [-50, 70],
            [55, 65],
            [70, -40],
          ].map(([x, y], i) => (
            <g key={i} transform={`translate(${x} ${y})`}>
              <circle r="7" fill="#121a28" stroke="#8b7355" strokeWidth="1" />
              <path
                d={`M0,-7 A7,7 0 0,${i % 2} 0,7 A4,7 0 0,${1 - (i % 2)} 0,-7`}
                fill="#ebe6dc"
                opacity="0.85"
              />
            </g>
          ))}
        </g>

        <g stroke="#a8906c" strokeWidth="0.8" fill="#ebe6dc" opacity="0.7">
          <line x1="120" y1="160" x2="180" y2="130" />
          <line x1="180" y1="130" x2="210" y2="190" />
          <line x1="210" y1="190" x2="150" y2="220" />
          <line x1="150" y1="220" x2="120" y2="160" />
          {[
            [120, 160],
            [180, 130],
            [210, 190],
            [150, 220],
          ].map(([x, y], i) => (
            <circle key={i} cx={x} cy={y} r="2" />
          ))}
        </g>

        <text
          x="48"
          y="740"
          fill="#5c7a9a"
          fontFamily="ui-monospace, monospace"
          fontSize="11"
          letterSpacing="2"
        >
          RA 19h 22m · DEC −22° 40′ · EPOCH J2000 · CLASSIFIED
        </text>
      </svg>
    </div>
  );
}
