# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Creators, producers, and storytellers who turn written stories, scripts, or voice narrations into cinematic multimedia — and need to supervise an autonomous AI production team without drowning in model chrome.

## Product Purpose

OrpheusAI transforms stories into finished productions (movie, podcast, trailer, reel) through specialised AI agents supervised by an AI Director. Success means a user can create a project, upload a story, monitor agents, review scenes, approve or regenerate, and export — without guidance.

## Positioning

A cinematic operating system where an AI Director orchestrates a team of autonomous creative agents through a living neural interface — not an AI video generator or a generic generative dashboard.

## Operating Context

- Frontend production environment: Dashboard, Projects, Production workspace, Characters, Assets, Exports, Settings
- Users observe agent collaboration, Director reasoning/confidence, scene quality, and selective regeneration
- Primary docs: `Frontend/docs/prd.md`, `Frontend/docs/graphic-style-guide.md`

## Capabilities

- Create and manage productions from story input (text, PDF, DOCX, voice)
- Visual workflow canvas for production pipeline / agent orchestration
- Real-time-style Director thinking, agent status, and confidence (mock-first)
- Scene review metaphors (film strip, heat, Scene DNA) reserved for later workspace

## Constraints

- First Dashboard ship is mock-data only (no production backend wiring required)
- Never expose raw LLM output; always Director framing (reasoning, confidence, task, delegated agent, expected outcome)
- Never use spinner-as-primary for AI waits — neural / thinking visualisation instead
- Accessibility: keyboard focus, `prefers-reduced-motion` respected

## Terminology

- **Director** — supervising AI; control centre voice
- **Agents** — Story Architect, Visual, Audio, Casting, Localization, Memory, Assembly
- **Production genome** — pipeline stages from Story → Export
- **Workflow canvas** — interactive node graph for composing the pipeline

## Brand commitments

- Visual world: **Colosseum Arena × Retro-Futurist Yellow** — parchment, charcoal, burnt-orange sun; Cormorant / DM Sans / Azeret Mono — shared by marketing and studio chrome
- Product framing never “AI video generator”
