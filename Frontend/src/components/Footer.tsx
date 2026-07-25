export function Footer() {
  return (
    <footer className="border-t border-pocket-border bg-pocket-card/50">
      <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
        <div className="flex flex-col items-center justify-between gap-4 sm:flex-row">
          <p className="text-sm text-zinc-500">
            OrpheusAI — Built for PocketFM Hackathon 2026
          </p>
          <div className="flex gap-6 text-sm text-zinc-500">
            <span>Frontend :3000</span>
            <span>Backend :8000</span>
            <span>GenAI :8001</span>
          </div>
        </div>
      </div>
    </footer>
  );
}
