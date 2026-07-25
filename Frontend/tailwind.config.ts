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
        ink: "#0a0a0a",
        charcoal: "#121212",
        surface: "#1a1a1a",
        paper: "#f2efe9",
        muted: "#8a8580",
        line: "#2a2a2a",
        accent: {
          DEFAULT: "#e10600",
          deep: "#b00000",
        },
        heat: {
          ok: "#2f6b3a",
          warn: "#c47a00",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "Georgia", "serif"],
        sans: ["var(--font-body)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      borderRadius: {
        none: "0px",
        sm: "2px",
        md: "4px",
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
      },
      animation: {
        "pulse-ring": "pulse-ring 2.2s ease-out infinite",
        heartbeat: "heartbeat 2.4s ease-in-out infinite",
        "node-focus": "node-focus 1.8s ease-in-out infinite",
        "edge-dash": "edge-dash 1.2s linear infinite",
        "think-fade": "think-fade 3s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};

export default config;
