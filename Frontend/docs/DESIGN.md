---
name: OrpheusAI
description: Cinematic OS — Poster Editorial neural studio
colors:
  ink: "#0a0a0a"
  charcoal: "#121212"
  surface: "#1a1a1a"
  paper: "#f2efe9"
  muted: "#8a8580"
  line: "#2a2a2a"
  accent: "#e10600"
  accent-deep: "#b00000"
  heat-ok: "#2f6b3a"
  heat-warn: "#c47a00"
typography:
  display:
    fontFamily: "Instrument Serif, Georgia, serif"
    fontWeight: 400
    letterSpacing: "-0.02em"
  body:
    fontFamily: "DM Sans, system-ui, sans-serif"
    fontWeight: 400
  mono:
    fontFamily: "IBM Plex Mono, ui-monospace, monospace"
rounded:
  none: "0px"
  sm: "2px"
  md: "4px"
spacing:
  sm: "8px"
  md: "16px"
  lg: "32px"
  xl: "48px"
---

# Design

<!-- impeccable:design-schema 1 -->

## Visual world

**Poster Editorial** — dark academia × street editorial collage energy translated into operable product UI. Near-black stages, paper-white type, a single aggressive **vivid red** accent, experimental display serif titles, film-grain texture, cut-out / focus-frame chrome. Confrontational craft — a studio wall, not purple AI glow or soft SaaS glass.

Moodboard: surreal mono+red poster grid (user-provided). Do not paste posters as chrome; extract the system.

## Color

| Token | Hex | Use |
|-------|-----|-----|
| ink | `#0a0a0a` | Page ground |
| charcoal | `#121212` | Stage / canvas bed |
| surface | `#1a1a1a` | Panels, nodes |
| paper | `#f2efe9` | Primary text |
| muted | `#8a8580` | Secondary labels |
| line | `#2a2a2a` | Hairlines, gutters |
| accent | `#e10600` | Focus, active agents, CTAs, synaptic pulse |
| accent-deep | `#b00000` | Pressed / deep accent |

No other brand accents. Heat metrics may use restrained green/amber only for quality heatmap semantics.

## Typography

- **Display:** Instrument Serif — titles, hero labels, Director voice headers
- **Body:** DM Sans — UI chrome, inspector, nav
- **Mono:** IBM Plex Mono — timestamps, scores, data

Strong contrast; display used with restraint; never Inter/Roboto as personality.

## Texture & devices

- Film-grain / paper noise overlay on stage surfaces (`grain` utility)
- Thin red rules and square focus frames for selection
- Collage / cut-out edges on workflow nodes (hard corners or micro-clip, not soft cards)
- Large whitespace; asymmetry; one focal point per page

## Components

- **Workflow nodes:** mono surface, hairline border, red focus frame when selected; pulse for active
- **Director inspector:** floating panel, reasoning + confidence ring + task + agent + outcome
- **Film-strip chips:** recent projects/exports as strip frames, not card grids
- **Nav:** quiet, typographic; accent only on active route

## Absolute bans

- Purple/indigo gradient themes, glow blobs, nested soft cards
- Spinner-as-primary loading; progress bars as Director confidence
- Raw LLM transcripts in UI
- Centered equal card dashboards
