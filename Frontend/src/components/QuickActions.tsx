import Link from "next/link";

const actions = [
  {
    href: "/studio",
    title: "Create Story",
    description: "Generate a new audio story from a prompt",
    cta: "Go to Studio →",
  },
  {
    href: "/library",
    title: "View Library",
    description: "See all your generated stories",
    cta: "Open Library →",
  },
];

export function QuickActions() {
  return (
    <section className="mb-20">
      <h2 className="mb-8 text-2xl font-bold text-white">Quick Actions</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        {actions.map((action) => (
          <Link
            key={action.href}
            href={action.href}
            className="group rounded-xl border border-pocket-border bg-gradient-to-br from-pocket-card to-pocket-dark p-6 transition-all hover:border-orpheus-500/50 hover:shadow-lg hover:shadow-orpheus-600/10"
          >
            <h3 className="mb-2 text-lg font-semibold text-white group-hover:text-orpheus-300">
              {action.title}
            </h3>
            <p className="mb-4 text-sm text-zinc-400">{action.description}</p>
            <span className="text-sm font-medium text-orpheus-400">{action.cta}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
