import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      spacing: {
        18: "4.5rem",
        22: "5.5rem",
        30: "7.5rem",
      },
      colors: {
        /* Studio chrome — Colosseum Arena (aligned with arena.*) */
        ink: "#141210",
        charcoal: "#1c1914",
        surface: "#252017",
        paper: "#e8d9a8",
        muted: "#8a7d68",
        line: "#2e2a24",
        accent: {
          DEFAULT: "#d4722a",
          deep: "#a8521c",
        },
        heat: {
          ok: "#5a7a4a",
          warn: "#a8521c",
        },
        obs: {
          void: "#0a0e14",
          navy: "#121a28",
          marble: "#ebe6dc",
          "marble-deep": "#d8d1c4",
          ink: "#14161c",
          brass: "#8b7355",
          "brass-bright": "#a8906c",
          muted: "#6b6560",
          "line-dark": "#2a3344",
          "line-light": "#c9c2b6",
          coord: "#5c7a9a",
        },
        arena: {
          charcoal: "#141210",
          ink: "#1c1914",
          parchment: "#e8d9a8",
          "parchment-deep": "#c9b882",
          sun: "#d4722a",
          "sun-deep": "#a8521c",
          sepia: "#8a7355",
          muted: "#6e6454",
          "line-dark": "#2e2a24",
          "line-light": "#c4b48a",
        },
      },
      fontFamily: {
        display: [
          "var(--font-arena-display)",
          "Georgia",
          "Times New Roman",
          "serif",
        ],
        sans: [
          "var(--font-arena-body)",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: ["var(--font-arena-mono)", "ui-monospace", "monospace"],
        "obs-display": ["var(--font-obs-display)", "Didot", "Georgia", "serif"],
        "obs-sans": ["var(--font-obs-body)", "Helvetica Neue", "system-ui", "sans-serif"],
        "obs-mono": ["var(--font-obs-mono)", "ui-monospace", "monospace"],
        "arena-display": [
          "var(--font-arena-display)",
          "Georgia",
          "Times New Roman",
          "serif",
        ],
        "arena-sans": [
          "var(--font-arena-body)",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        "arena-mono": [
          "var(--font-arena-mono)",
          "ui-monospace",
          "monospace",
        ],
      },
      keyframes: {
        "pulse-ring": {
          "0%": { transform: "scale(1)", opacity: "0.55" },
          "70%": { transform: "scale(1.55)", opacity: "0" },
          "100%": { transform: "scale(1.55)", opacity: "0" },
        },
        heartbeat: {
          "0%, 100%": { transform: "scale(1)", opacity: "1" },
          "40%": { transform: "scale(1.06)", opacity: "0.85" },
          "55%": { transform: "scale(1)", opacity: "1" },
        },
        "node-focus": {
          "0%, 100%": { transform: "scale(1.1)" },
          "50%": { transform: "scale(1.16)" },
        },
        "edge-dash": {
          to: { strokeDashoffset: "-24" },
        },
        "think-fade": {
          "0%, 100%": { opacity: "0.45" },
          "50%": { opacity: "1" },
        },
        "obs-orbit": {
          to: { transform: "rotate(360deg)" },
        },
      },
      animation: {
        "pulse-ring": "pulse-ring 2.2s ease-out infinite",
        heartbeat: "heartbeat 2.4s ease-in-out infinite",
        "node-focus": "node-focus 1.8s ease-in-out infinite",
        "edge-dash": "edge-dash 1.2s linear infinite",
        "think-fade": "think-fade 3s ease-in-out infinite",
        "obs-orbit": "obs-orbit 120s linear infinite",
        "obs-orbit-slow": "obs-orbit 180s linear infinite",
        "obs-orbit-fast": "obs-orbit 64s linear infinite",
      },
    },
  },
  plugins: [],
};

export default config;
