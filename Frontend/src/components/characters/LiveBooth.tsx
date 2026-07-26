"use client";

import { useEffect, useRef, useState } from "react";
import {
  captureVideoFrame,
  platePrompt,
  type PlateAngle,
} from "@/lib/mock/session-characters";

export function LiveBooth({
  activeAngle,
  onCapture,
}: {
  activeAngle: PlateAngle;
  onCapture: (dataUrl: string) => void;
}) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [capturing, setCapturing] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function start() {
      setError(null);
      setReady(false);
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: "user", width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        streamRef.current = stream;
        const video = videoRef.current;
        if (video) {
          video.srcObject = stream;
          await video.play();
          setReady(true);
        }
      } catch {
        if (!cancelled) {
          setError(
            "Camera blocked or unavailable. Use plate uploads instead — casting still locks.",
          );
        }
      }
    }

    void start();

    return () => {
      cancelled = true;
      streamRef.current?.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    };
  }, []);

  async function handleCapture() {
    const video = videoRef.current;
    if (!video || !ready || capturing) return;
    setCapturing(true);
    try {
      const dataUrl = await captureVideoFrame(video);
      onCapture(dataUrl);
    } catch {
      setError("Could not capture frame. Try again or upload a still.");
    } finally {
      setCapturing(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="relative aspect-[4/3] overflow-hidden border border-arena-line-dark bg-arena-charcoal cutout">
        {error ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
            <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sun">
              Live booth offline
            </p>
            <p className="max-w-sm text-sm text-arena-sepia">{error}</p>
          </div>
        ) : (
          <>
            <video
              ref={videoRef}
              playsInline
              muted
              className="h-full w-full scale-x-[-1] object-cover"
            />
            {/* Cut-out reticle */}
            <div className="pointer-events-none absolute inset-0">
              <div className="absolute inset-[12%] border border-arena-sun/50" />
              <div className="absolute left-[12%] top-[12%] h-4 w-4 border-l-2 border-t-2 border-arena-sun" />
              <div className="absolute right-[12%] top-[12%] h-4 w-4 border-r-2 border-t-2 border-arena-sun" />
              <div className="absolute bottom-[12%] left-[12%] h-4 w-4 border-b-2 border-l-2 border-arena-sun" />
              <div className="absolute bottom-[12%] right-[12%] h-4 w-4 border-b-2 border-r-2 border-arena-sun" />
            </div>
            <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-ink/90 to-transparent px-4 py-4">
              <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sun">
                Director cue
              </p>
              <p className="mt-1 font-display text-xl text-arena-parchment">
                {platePrompt(activeAngle)}
              </p>
            </div>
          </>
        )}
      </div>

      <button
        type="button"
        disabled={!ready || Boolean(error) || capturing}
        onClick={() => void handleCapture()}
        className="border border-arena-sun bg-arena-sun px-4 py-3 font-mono text-[11px] uppercase tracking-[0.16em] text-arena-charcoal disabled:cursor-not-allowed disabled:opacity-30"
      >
        {capturing ? "Capturing…" : "Capture plate"}
      </button>
    </div>
  );
}
