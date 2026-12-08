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
    <div className="flex items-center gap-5">
      <Show when="signed-out">
        <SignInButton mode="modal">
          <button
            type="button"
            className="font-arena-sans text-[12px] font-normal tracking-wide text-arena-parchment/60 transition hover:text-arena-parchment"
          >
            Sign in
          </button>
        </SignInButton>
        <SignUpButton mode="modal">
          <button
            type="button"
            className="font-arena-sans text-[12px] font-normal tracking-wide text-arena-sun transition hover:text-arena-parchment"
          >
            Sign up
          </button>
        </SignUpButton>
      </Show>
      <Show when="signed-in">
        <div className="flex items-center gap-4">
          <Link
            href="/projects"
            className="hidden font-arena-sans text-[12px] font-normal tracking-wide text-arena-parchment/60 transition hover:text-arena-parchment xl:inline"
          >
            Studio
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
