"use client";

import Link from "next/link";
import type {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
} from "react";

const fieldBase =
  "w-full bg-[#0c0b09]/80 text-arena-parchment outline-none transition placeholder:text-arena-parchment/30 border border-arena-parchment/15 focus:border-arena-sun focus:ring-1 focus:ring-arena-sun/35 disabled:opacity-40";

const labelCls =
  "mb-2 block font-arena-sans text-[11px] font-normal uppercase tracking-[0.2em] text-arena-sepia";

type ButtonVariant = "primary" | "secondary" | "ghost";

const buttonVariants: Record<ButtonVariant, string> = {
  primary:
    "border border-[#d4722a] bg-[#d4722a] text-white hover:border-[#a8521c] hover:bg-[#a8521c] hover:text-white disabled:opacity-40",
  secondary:
    "border border-[#e8d9a8] bg-[#e8d9a8] text-[#141210] hover:bg-[#f2efe9] hover:border-[#f2efe9] disabled:opacity-40",
  ghost:
    "border border-transparent bg-transparent text-[#8a7d68] hover:text-[#d4722a] disabled:opacity-40",
};

export function StudioLabel({
  htmlFor,
  children,
}: {
  htmlFor?: string;
  children: React.ReactNode;
}) {
  return (
    <label htmlFor={htmlFor} className={labelCls}>
      {children}
    </label>
  );
}

export function StudioInput({
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...props}
      className={`${fieldBase} px-4 py-3 font-arena-sans text-[15px] font-light ${className}`}
    />
  );
}

export function StudioTextarea({
  className = "",
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={`${fieldBase} resize-y px-4 py-4 font-arena-display text-xl font-medium leading-snug tracking-[-0.02em] md:text-2xl ${className}`}
    />
  );
}

export function StudioSelect({
  className = "",
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={`${fieldBase} px-3 py-2.5 font-arena-sans text-[12px] uppercase tracking-[0.14em] ${className}`}
    >
      {children}
    </select>
  );
}

export function StudioButton({
  variant = "primary",
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 px-5 py-2.5 font-arena-sans text-[11px] font-normal uppercase tracking-[0.16em] transition disabled:cursor-not-allowed ${buttonVariants[variant]} ${className}`}
    >
      {children}
    </button>
  );
}

export function StudioLinkButton({
  href,
  variant = "primary",
  className = "",
  children,
}: {
  href: string;
  variant?: ButtonVariant;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      className={`inline-flex items-center justify-center gap-2 px-5 py-2.5 font-arena-sans text-[11px] font-normal uppercase tracking-[0.16em] transition ${buttonVariants[variant]} ${className}`}
    >
      {children}
    </Link>
  );
}
