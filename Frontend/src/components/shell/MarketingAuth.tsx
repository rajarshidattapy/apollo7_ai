"use client";

import {
  SignInButton,
  SignUpButton,
  Show,
  UserButton,
} from "@clerk/nextjs";
import Link from "next/link";

export function MarketingAuth() {
  return (
    <div className="flex items-center gap-4">
      <Show when="signed-out">
        <SignInButton mode="modal">
          <button
            type="button"
            className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/70 transition hover:text-accent"
          >
            Sign in
          </button>
        </SignInButton>
        <SignUpButton mode="modal">
          <button
            type="button"
            className="font-mono text-[11px] uppercase tracking-[0.16em] text-accent transition hover:text-paper"
          >
            Sign up
          </button>
        </SignUpButton>
      </Show>
      <Show when="signed-in">
        <div className="flex items-center gap-4">
          <Link
            href="/projects"
            className="font-mono text-[11px] uppercase tracking-[0.16em] text-paper/70 transition hover:text-accent"
          >
            Enter studio →
          </Link>
          <UserButton
            appearance={{
              elements: {
                avatarBox: "h-8 w-8",
              },
            }}
          />
        </div>
      </Show>
    </div>
  );
}
