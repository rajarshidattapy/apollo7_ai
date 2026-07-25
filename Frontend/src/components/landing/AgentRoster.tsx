const agents = [
  {
    name: "Story Architect",
    role: "Structures the screenplay and scene boundaries.",
  },
  {
    name: "Casting Agent",
    role: "Locks appearance, voice, and consistency scores.",
  },
  {
    name: "Visual Agent",
    role: "Generates plates, framing, and scene image passes.",
  },
  {
    name: "Audio Agent",
    role: "Dialogue, narration, underscore, and mix.",
  },
  {
    name: "Localization Agent",
    role: "Voices, subtitles, and cultural adaptation.",
  },
  {
    name: "Final Assembly",
    role: "Compiles the continuous cut for export.",
  },
];

/** Editorial roster — hairline rows, not feature cards. */
export function AgentRoster() {
  return (
    <ul className="border-t border-line">
      {agents.map((agent, i) => (
        <li
          key={agent.name}
          className="group grid grid-cols-[auto_1fr] gap-6 border-b border-line py-6 transition hover:bg-surface/40 md:grid-cols-[5rem_1fr_1.2fr] md:gap-10 md:py-8"
        >
          <span className="font-mono text-[11px] text-arena-sun">
            {String(i + 1).padStart(2, "0")}
          </span>
          <div className="flex items-center gap-3 md:contents">
            <p className="font-display text-2xl text-paper md:text-3xl">
              {agent.name}
            </p>
            <p className="col-span-2 text-sm leading-relaxed text-muted md:col-span-1 md:text-base">
              {agent.role}
            </p>
          </div>
          <span className="col-span-2 hidden h-px w-0 bg-arena-sun transition-all duration-300 group-hover:w-16 md:col-span-1 md:mt-3 md:block md:justify-self-end" />
        </li>
      ))}
    </ul>
  );
}
