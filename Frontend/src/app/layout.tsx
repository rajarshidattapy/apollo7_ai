import { ClerkProvider } from "@clerk/nextjs";
import type { Metadata } from "next";
import {
  arenaBody,
  arenaDisplay,
  arenaMono,
} from "@/lib/arena-fonts";
import "./globals.css";

export const metadata: Metadata = {
  title: "Apollo7",
  description:
    "A cinematic operating system — AI Director as magister, agents as cohorts.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${arenaDisplay.variable} ${arenaBody.variable} ${arenaMono.variable}`}
    >
      <body className="min-h-screen bg-ink font-sans font-light text-paper antialiased">
        <ClerkProvider>{children}</ClerkProvider>
      </body>
    </html>
  );
}
