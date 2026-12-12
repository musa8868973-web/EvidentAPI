import { createContext, useCallback, useContext, useState, type ReactNode } from "react";

import { CheckCircleIcon, AlertTriangleIcon, XIcon } from "../components/Icons";

type ToastKind = "success" | "error" | "info";

interface ToastItem {
  id: number;
  kind: ToastKind;
  message: string;
}

interface ToastContextValue {
  showToast: (message: string, kind?: ToastKind) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback(
    (message: string, kind: ToastKind = "success") => {
      const id = Date.now() + Math.floor(Math.random() * 1000);
      setToasts((prev) => [...prev.slice(-3), { id, kind, message }]);
      window.setTimeout(() => dismiss(id), 4000);
    },
    [dismiss],
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      {toasts.length > 0 ? (
        <div
          aria-live="polite"
          className="fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
        >
          {toasts.map((t) => {
            const style =
              t.kind === "error"
                ? "border-alert-fg/30 bg-alert-bg text-alert-fg"
                : t.kind === "info"
                  ? "border-hairline bg-card text-ink"
                  : "border-teal/30 bg-card text-ink";
            return (
              <div
                key={t.id}
                className={`animate-dropdown-enter flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5 text-xs font-medium shadow-lg ${style}`}
              >
                <span className="flex items-center gap-2">
                  {t.kind === "error" ? (
                    <AlertTriangleIcon className="h-4 w-4 shrink-0 text-alert-fg" />
                  ) : (
                    <CheckCircleIcon className="h-4 w-4 shrink-0 text-ok" />
                  )}
                  <span>{t.message}</span>
                </span>
                <button
                  type="button"
                  aria-label="Dismiss notification"
                  onClick={() => dismiss(t.id)}
                  className="rounded p-0.5 text-ink-muted hover:bg-canvas hover:text-ink"
                >
                  <XIcon className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
        </div>
      ) : null}
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
