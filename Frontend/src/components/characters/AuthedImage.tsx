"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import { fetchCharacterAssetObjectUrl } from "@/lib/api";

function needsAuthFetch(src: string | null | undefined): boolean {
  if (!src) return false;
  return src.startsWith("/v1/") || src.includes("/v1/projects/");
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
  /** Instant local preview (data/blob) while a protected URL loads. */
  fallbackSrc?: string | null;
}) {
  const { getToken, isSignedIn } = useAuth();
  const initial =
    src && !needsAuthFetch(src)
      ? src
      : fallbackSrc && !needsAuthFetch(fallbackSrc)
        ? fallbackSrc
        : null;
  const [resolved, setResolved] = useState<string | null>(initial);

  useEffect(() => {
    if (!src) {
      setResolved(
        fallbackSrc && !needsAuthFetch(fallbackSrc) ? fallbackSrc : null,
      );
      return;
    }
    if (!needsAuthFetch(src)) {
      setResolved(src);
      return;
    }

    // Show local fallback immediately while Clerk fetch runs
    if (fallbackSrc && !needsAuthFetch(fallbackSrc)) {
      setResolved(fallbackSrc);
    }

    if (!isSignedIn) return;

    let cancelled = false;
    let objectUrl: string | null = null;
    void (async () => {
      try {
        objectUrl = await fetchCharacterAssetObjectUrl(() => getToken(), src);
        if (!cancelled) setResolved(objectUrl);
      } catch {
        if (!cancelled && fallbackSrc && !needsAuthFetch(fallbackSrc)) {
          setResolved(fallbackSrc);
        } else if (!cancelled) {
          setResolved(null);
        }
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src, fallbackSrc, isSignedIn, getToken]);

  if (!resolved) {
    return <div className={className} aria-label={alt} />;
  }

  // eslint-disable-next-line @next/next/no-img-element
  return <img src={resolved} alt={alt} className={className} />;
}
