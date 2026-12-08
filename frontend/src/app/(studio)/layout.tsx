import { StudioNav } from "@/components/shell/StudioNav";
import "@/app/(marketing)/arena.css";

export default function StudioLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="arena flex min-h-screen flex-col bg-[#141210] font-arena-sans font-light text-[#e8d9a8]">
      <div className="relative z-10 flex min-h-screen flex-col">
        <StudioNav />
        <main className="relative flex min-h-0 flex-1 flex-col">{children}</main>
      </div>
    </div>
  );
}
