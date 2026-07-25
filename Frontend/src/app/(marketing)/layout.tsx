import Link from "next/link";
import { MarketingAuth } from "@/components/shell/MarketingAuth";

export default function MarketingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="grain flex min-h-screen flex-col bg-ink">
      <header className="absolute inset-x-0 top-0 z-50 flex h-16 items-center justify-between px-6 md:px-14 lg:px-20">
        <Link
          href="/"
          className="font-display text-2xl tracking-tight text-paper"
        >
          Orpheus
        </Link>
        <MarketingAuth />
      </header>
      <main className="relative z-10 flex flex-1 flex-col">{children}</main>
    </div>
  );
}
