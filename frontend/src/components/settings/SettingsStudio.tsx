"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Show,
  SignInButton,
  UserButton,
  useUser,
} from "@clerk/nextjs";
import {
  DEFAULT_SETTINGS,
  SETTINGS_EVENT,
  SETTINGS_SECTIONS,
  loadSettings,
  patchSettings,
  resetSettings,
  type SettingsSection,
  type StudioSettings,
} from "@/lib/mock/session-settings";
import {
  STUDIO_RAIL,
  STUDIO_RAIL_CTA,
  STUDIO_RAIL_INDEX,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
  STUDIO_RAIL_TITLE,
} from "@/lib/studio-rail";
import {
  StudioButton,
  StudioSelect,
} from "@/components/studio/StudioControls";

function Toggle({
  on,
  onChange,
  label,
}: {
  on: boolean;
  onChange: (next: boolean) => void;
  label: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={() => onChange(!on)}
      className={`relative h-7 w-12 shrink-0 border transition ${
        on ? "border-arena-sun bg-arena-sun/25" : "border-arena-line-dark bg-arena-charcoal"
      }`}
    >
      <span
        className={`absolute top-0.5 h-5 w-5 transition-all ${
          on ? "left-6 bg-arena-sun" : "left-0.5 bg-arena-parchment"
        }`}
      />
    </button>
  );
}

function Row({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 border-b border-arena-line-dark py-5">
      <div className="min-w-0 max-w-md">
        <p className="font-mono text-[11px] uppercase tracking-[0.14em] text-arena-parchment">
          {label}
        </p>
        {hint ? (
          <p className="mt-1.5 text-sm leading-relaxed text-arena-sepia">{hint}</p>
        ) : null}
      </div>
      <div className="flex shrink-0 items-center gap-3">{children}</div>
    </div>
  );
}

function SelectField({
  value,
  options,
  onChange,
}: {
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <StudioSelect
      value={value}
      onChange={(e) => onChange(e.target.value)}
    >
      {options.map((o) => (
        <option key={o.value} value={o.value}>
          {o.label}
        </option>
      ))}
    </StudioSelect>
  );
}

export function SettingsStudio() {
  const { user, isSignedIn } = useUser();
  const [section, setSection] = useState<SettingsSection>("account");
  const [settings, setSettings] = useState<StudioSettings>(DEFAULT_SETTINGS);
  const [ready, setReady] = useState(false);
  const [savedFlash, setSavedFlash] = useState(false);

  const refresh = useCallback(() => {
    setSettings(loadSettings());
    setReady(true);
  }, []);

  useEffect(() => {
    refresh();
    const onEvt = () => refresh();
    window.addEventListener(SETTINGS_EVENT, onEvt);
    return () => window.removeEventListener(SETTINGS_EVENT, onEvt);
  }, [refresh]);

  function update(patch: Partial<StudioSettings>) {
    const next = patchSettings(patch);
    setSettings(next);
    setSavedFlash(true);
    window.setTimeout(() => setSavedFlash(false), 1200);
  }

  const active = SETTINGS_SECTIONS.find((s) => s.id === section)!;

  return (
    <div className="relative flex min-h-0 flex-1 flex-col lg:flex-row">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_85%_10%,rgba(212,114,42,0.1),transparent_42%)]" />

      {/* Category rail — film strip of preferences */}
      <aside className={`relative z-10 ${STUDIO_RAIL}`}>
        <div className="px-6 pb-4 pt-8 md:px-8 md:pt-10">
          <p className={`${STUDIO_RAIL_LABEL} text-arena-sun`}>Control booth</p>
          <h1 className={`mt-3 ${STUDIO_RAIL_TITLE} text-arena-parchment`}>
            Settings
          </h1>
          <p className="mt-4 text-sm font-light leading-relaxed text-arena-sepia">
            Quiet utilities for a loud studio. The Director reads these before
            every call.
          </p>
        </div>

        <nav className="flex-1 overflow-y-auto px-2 py-2 md:px-3" aria-label="Settings">
          <ul>
            {SETTINGS_SECTIONS.map((s) => {
              const on = s.id === section;
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => setSection(s.id)}
                    className={`grid w-full grid-cols-[2.5rem_1fr] gap-3 px-4 py-5 text-left transition md:px-5 ${
                      on
                        ? "bg-arena-charcoal/40"
                        : "hover:bg-arena-charcoal/25"
                    }`}
                  >
                    <span className={`${STUDIO_RAIL_INDEX} text-arena-sepia`}>
                      {s.index}
                    </span>
                    <span
                      className={`${STUDIO_RAIL_CTA} ${
                        on ? "text-arena-sun" : "text-arena-parchment"
                      }`}
                    >
                      {s.label}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="px-6 pb-8 md:px-8">
          <p className={`${STUDIO_RAIL_META} text-arena-sepia`}>
            {savedFlash ? (
              <span className="text-arena-sun">Director noted · saved</span>
            ) : ready ? (
              "Session preferences · local"
            ) : (
              "Loading…"
            )}
          </p>
          <button
            type="button"
            onClick={() => {
              setSettings(resetSettings());
              setSavedFlash(true);
              window.setTimeout(() => setSavedFlash(false), 1200);
            }}
            className={`mt-3 ${STUDIO_RAIL_CTA} text-arena-sepia transition hover:text-arena-sun`}
          >
            Reset to Director defaults
          </button>
        </div>
      </aside>

      {/* Active stage */}
      <section className="relative z-10 flex min-w-0 flex-1 flex-col">
        <header className="border-b border-arena-line-dark px-6 py-8 md:px-10 lg:px-14">
          <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sepia">
            {active.index} · {active.label}
          </p>
          <h2 className="mt-2 max-w-xl font-display text-3xl text-arena-parchment md:text-4xl">
            {active.blurb}
          </h2>
        </header>

        <div className="flex-1 overflow-y-auto px-6 py-8 md:px-10 lg:px-14">
          <div className="max-w-2xl">
            {section === "account" ? (
              <div>
                <Show when="signed-out">
                  <Row
                    label="Studio identity"
                    hint="Sign in so the Director can attach locks and jobs to your slate."
                  >
                    <SignInButton mode="modal">
                      <StudioButton type="button">Sign in</StudioButton>
                    </SignInButton>
                  </Row>
                </Show>
                <Show when="signed-in">
                  <Row
                    label="Signed in"
                    hint={
                      user
                        ? `${user.fullName || user.username || "Creator"} · ${
                            user.primaryEmailAddress?.emailAddress ?? "—"
                          }`
                        : "Clerk session active"
                    }
                  >
                    <UserButton
                      appearance={{
                        elements: { avatarBox: "h-10 w-10" },
                      }}
                    />
                  </Row>
                  <Row
                    label="Clerk account"
                    hint="Profile, security, and session devices live in Clerk."
                  >
                    <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sun">
                      Linked
                    </span>
                  </Row>
                </Show>
                <Row
                  label="Auth bridge"
                  hint="Frontend Clerk JWT → Backend /v1 routes. Character jobs require a signed-in Director."
                >
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                    {isSignedIn ? "Online" : "Offline"}
                  </span>
                </Row>
              </div>
            ) : null}

            {section === "providers" ? (
              <div>
                <Row
                  label="Image lock model"
                  hint="Used by the Character Normalization app for normalized plates and angle grids."
                >
                  <SelectField
                    value={settings.imageModel}
                    onChange={(v) => update({ imageModel: v })}
                    options={[
                      {
                        value: "gpt-image-2-2026-04-21",
                        label: "gpt-image-2-2026-04-21",
                      },
                      {
                        value: "Director choose",
                        label: "Director choose",
                      },
                    ]}
                  />
                </Row>
                <Row
                  label="Director reasoning"
                  hint="Framing model for Thinking Stream and review language — not raw transcripts."
                >
                  <SelectField
                    value={settings.directorModel}
                    onChange={(v) => update({ directorModel: v })}
                    options={[
                      { value: "Director default", label: "Director default" },
                      { value: "Craft-first", label: "Craft-first" },
                      { value: "Speed-first", label: "Speed-first" },
                    ]}
                  />
                </Row>
                <p className="mt-8 border border-arena-line-dark bg-arena-ink/60 px-4 py-3 font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                  Provider keys stay on the Backend / Databricks secret scope —
                  never in the browser.
                </p>
              </div>
            ) : null}

            {section === "notifications" ? (
              <div>
                {(
                  [
                    [
                      "notifyProductionComplete",
                      "Production completed",
                      "Genome reaches complete stage.",
                    ],
                    [
                      "notifyExportComplete",
                      "Export completed",
                      "Deliverable ready to download.",
                    ],
                    [
                      "notifySceneApproved",
                      "Scene approved",
                      "Director lock accepted on a scene.",
                    ],
                    [
                      "notifyRegenerationFailed",
                      "Regeneration failed",
                      "Casting or media agent could not finish.",
                    ],
                    [
                      "notifyReviewReady",
                      "New review available",
                      "Critic or Director review landed.",
                    ],
                  ] as const
                ).map(([key, label, hint]) => (
                  <Row key={key} label={label} hint={hint}>
                    <Toggle
                      label={label}
                      on={settings[key]}
                      onChange={(on) => update({ [key]: on })}
                    />
                  </Row>
                ))}
              </div>
            ) : null}

            {section === "workspace" ? (
              <div>
                <Row
                  label="Timeline density"
                  hint="How much scene chrome the production strip shows."
                >
                  <SelectField
                    value={settings.timelineDensity}
                    onChange={(v) =>
                      update({
                        timelineDensity: v as StudioSettings["timelineDensity"],
                      })
                    }
                    options={[
                      { value: "compact", label: "Compact" },
                      { value: "standard", label: "Standard" },
                      { value: "wide", label: "Wide" },
                    ]}
                  />
                </Row>
                <Row
                  label="Director Thinking Stream"
                  hint="Replace dead loading with Director present-tense lines."
                >
                  <Toggle
                    label="Director Thinking Stream"
                    on={settings.showDirectorStream}
                    onChange={(on) => update({ showDirectorStream: on })}
                  />
                </Row>
                <Row
                  label="Agent pulse"
                  hint="Show which specialist is live on the constellation."
                >
                  <Toggle
                    label="Agent pulse"
                    on={settings.showAgentPulse}
                    onChange={(on) => update({ showAgentPulse: on })}
                  />
                </Row>
              </div>
            ) : null}

            {section === "exports" ? (
              <div>
                <Row
                  label="Default format"
                  hint="Pre-selected when you open the export booth."
                >
                  <SelectField
                    value={settings.defaultExportFormat}
                    onChange={(v) =>
                      update({
                        defaultExportFormat:
                          v as StudioSettings["defaultExportFormat"],
                      })
                    }
                    options={[
                      { value: "Movie", label: "Movie" },
                      { value: "Trailer", label: "Trailer" },
                      { value: "Reel", label: "Reel" },
                      { value: "Podcast", label: "Podcast" },
                    ]}
                  />
                </Row>
                <Row
                  label="Default aspect"
                  hint="Frame ratio for new export jobs."
                >
                  <SelectField
                    value={settings.defaultAspect}
                    onChange={(v) =>
                      update({
                        defaultAspect: v as StudioSettings["defaultAspect"],
                      })
                    }
                    options={[
                      { value: "16:9", label: "16:9" },
                      { value: "9:16", label: "9:16" },
                      { value: "1:1", label: "1:1" },
                    ]}
                  />
                </Row>
              </div>
            ) : null}

            {section === "services" ? (
              <div>
                <Row
                  label="Clerk"
                  hint="Session identity for the cinematic OS."
                >
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sun">
                    {isSignedIn ? "Connected" : "Awaiting sign-in"}
                  </span>
                </Row>
                <Row
                  label="Character Normalization"
                  hint="Databricks App for identity lock — Backend proxies with a workspace token."
                >
                  <Toggle
                    label="Character Normalization"
                    on={settings.databricksCharacterApp}
                    onChange={(on) =>
                      update({ databricksCharacterApp: on })
                    }
                  />
                </Row>
                <Row
                  label="Orpheus Backend"
                  hint="Projects, media assets, and character lock persistence."
                >
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
                    localhost:8000
                  </span>
                </Row>
                <p className="mt-8 text-sm leading-relaxed text-arena-sepia">
                  Service tokens and OpenAI keys never leave the Backend or
                  Databricks secret scope. Rotate{" "}
                  <span className="text-arena-parchment">CHARACTER_SERVICE_TOKEN</span>{" "}
                  when Databricks OAuth expires.
                </p>
              </div>
            ) : null}
          </div>
        </div>
      </section>
    </div>
  );
}
