import { StudioNav } from "@/components/shell/StudioNav";

export default function StudioLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="grain flex min-h-screen flex-col bg-ink">
      <StudioNav />
      <main className="relative z-10 flex flex-1 flex-col">{children}</main>
    </div>
  );
}
