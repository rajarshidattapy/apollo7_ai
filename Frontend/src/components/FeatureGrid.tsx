const features = [
  {
    title: "Script Generation",
    description: "Generate compelling audio story scripts from prompts using GenAI.",
    icon: "📝",
  },
  {
    title: "Voice Synthesis",
    description: "Convert scripts into natural-sounding narration for your stories.",
    icon: "🎙️",
  },
  {
    title: "Story Library",
    description: "Browse, manage, and organize your generated audio content.",
    icon: "📚",
  },
  {
    title: "Real-time Pipeline",
    description: "Frontend → Backend → GenAI microservice architecture ready to extend.",
    icon: "⚡",
  },
];

export function FeatureGrid() {
  return (
    <section className="mb-16">
      <h2 className="mb-2 text-2xl font-bold text-white">Platform Features</h2>
      <p className="mb-8 text-zinc-400">Scaffold ready — plug in your hackathon logic here.</p>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {features.map((feature) => (
          <div
            key={feature.title}
            className="group rounded-xl border border-pocket-border bg-pocket-card p-6 transition-colors hover:border-orpheus-600/50"
          >
            <div className="mb-4 text-3xl">{feature.icon}</div>
            <h3 className="mb-2 font-semibold text-white">{feature.title}</h3>
            <p className="text-sm text-zinc-400">{feature.description}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
