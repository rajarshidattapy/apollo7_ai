"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import { fetchCharacterAssetObjectUrl } from "@/lib/api";

function needsAuthFetch(src: string | null | undefined): boolean {
  if (!src) return false;
  // Backend Clerk routes — never load these as bare <img> src.
  if (src.startsWith("/v1/") || src.includes("/v1/projects/")) return true;
  // Databricks Files API URLs require a bearer token; use job asset proxy instead.
  if (src.includes("databricks.com") || src.includes("/api/2.0/fs/files")) {
    return true;
  }
  return false;
}

function publicFallback(src: string | null | undefined): string | null {
  if (!src) return null;
  if (needsAuthFetch(src)) return null;
  if (src.startsWith("data:") || src.startsWith("blob:") || src.startsWith("/cast-assets/") || src.startsWith("http")) {
    return src;
  }
  return src.startsWith("/") ? src : null;
}

/** Renders images that may be Clerk-protected Backend paths. */
export function AuthedImage({
  src,
  alt,
  className,
  fallbackSrc,
}: {
  src: string | null | undefined;
  alt: string;
  className?: string;
  /** Instant local preview (data/blob/public) while a protected URL loads. */
  fallbackSrc?: string | null;
}) {
  const { getToken, isSignedIn } = useAuth();
  const getTokenRef = useRef(getToken);
  getTokenRef.current = getToken;

  const initial =
    src && !needsAuthFetch(src)
      ? src
      : publicFallback(fallbackSrc);
  const [resolved, setResolved] = useState<string | null>(initial);

  useEffect(() => {
    const fallback = publicFallback(fallbackSrc);

    if (!src) {
      setResolved(fallback);
      return;
    }
    if (!needsAuthFetch(src)) {
      setResolved(src);
      return;
    }

    // Show local/public fallback immediately while Clerk fetch runs
    if (fallback) setResolved(fallback);
    if (!isSignedIn) return;

    let cancelled = false;
    let objectUrl: string | null = null;
    void (async () => {
      try {
        objectUrl = await fetchCharacterAssetObjectUrl(
          () => getTokenRef.current(),
          src,
        );
        if (!cancelled) setResolved(objectUrl);
      } catch {
        if (!cancelled) setResolved(fallback);
      }
    })();

    return () => {
      cancelled = true;
      // Defer revoke so the <img> can unmount before the blob URL dies.
      if (objectUrl) {
        const toRevoke = objectUrl;
        window.setTimeout(() => URL.revokeObjectURL(toRevoke), 0);
      }
    };
    // Intentionally omit getToken — Clerk recreates it every render and was
    // revoking blob URLs mid-display.
  }, [src, fallbackSrc, isSignedIn]);

  const safeSrc =
    typeof resolved === "string" && resolved.trim().length > 0 ? resolved : null;

  if (!safeSrc) {
    return (
      <div
        className={className}
        role="img"
        aria-label={alt}
        style={{ backgroundColor: "#1a1814" }}
      />
    );
  }

  // eslint-disable-next-line @next/next/no-img-element -- authenticated blob:/cast-assets URLs
  return <img src={safeSrc} alt={alt} className={className} />;
}
