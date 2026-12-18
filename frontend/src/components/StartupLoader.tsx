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
    const timer = window.setTimeout(() => setMinDisplayDone(true), 1200);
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
        <img
          src="/favicon.png"
          alt="EvidentAPI"
          className="h-20 w-20 object-contain sm:h-24 sm:w-24"
        />

        <div
          aria-hidden="true"
          className="mt-6 h-1 w-28 overflow-hidden rounded-full bg-white/10 sm:w-32"
        >
          <div className="animate-loader-bar h-full w-1/3 rounded-full bg-teal" />
        </div>
      </div>
    </div>
  );
}
