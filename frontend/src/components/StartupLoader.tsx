import { useEffect, useState } from "react";

interface StartupLoaderProps {
  /** True once essential startup initialization (auth session + fonts) has settled. */
  isReady: boolean;
}

export function StartupLoader({ isReady }: StartupLoaderProps) {
  const [fontsReady, setFontsReady] = useState(false);
  const [minDisplayDone, setMinDisplayDone] = useState(() =>
    typeof window !== "undefined" &&
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
  );
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    if (minDisplayDone) return;
    const timer = window.setTimeout(() => setMinDisplayDone(true), 1000);
    return () => window.clearTimeout(timer);
  }, [minDisplayDone]);

  useEffect(() => {
    let active = true;
    if ("fonts" in document && document.fonts?.ready) {
      void document.fonts.ready.then(() => {
        if (active) setFontsReady(true);
      });
    } else {
      const raf = requestAnimationFrame(() => {
        if (active) setFontsReady(true);
      });
      return () => {
        active = false;
        cancelAnimationFrame(raf);
      };
    }
    return () => {
      active = false;
    };
  }, []);

  const canHide = isReady && fontsReady && minDisplayDone;

  useEffect(() => {
    if (!canHide || dismissed) return;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      setDismissed(true);
      return;
    }
    const timer = window.setTimeout(() => setDismissed(true), 280);
    return () => window.clearTimeout(timer);
  }, [canHide, dismissed]);

  if (dismissed) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      aria-label="Loading EvidentAPI"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center bg-nav px-6 text-white transition-opacity duration-300 ${
        canHide ? "pointer-events-none opacity-0" : "opacity-100"
      }`}
    >
      <div className="animate-logo-pop flex flex-col items-center text-center">
        <div className="flex h-16 w-16 items-center justify-center rounded-2xl border border-white/10 bg-nav-elevated shadow-lg sm:h-20 sm:w-20">
          <img
            src="/favicon.png"
            alt="EvidentAPI"
            className="h-11 w-11 rounded-lg object-contain sm:h-14 sm:w-14"
          />
        </div>

        <div className="mt-4 text-lg font-semibold tracking-tight text-white sm:text-xl">
          EvidentAPI
        </div>
        <p className="mt-1 text-xs text-white/60 sm:text-sm">
          Reliability. Backed by Evidence.
        </p>

        <div
          aria-hidden="true"
          className="mt-6 h-1 w-32 overflow-hidden rounded-full bg-white/10 sm:w-40"
        >
          <div className="animate-loader-bar h-full w-1/3 rounded-full bg-teal" />
        </div>
      </div>
    </div>
  );
}
