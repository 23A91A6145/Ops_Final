import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  ToastContext,
  useToast,
  type NotifyOptions,
  type Toast,
  type ToastTone,
} from "../lib/toast-context";
import { BellIcon } from "./icons";
import { Badge, Button } from "./ui";

const TONE_CLASS: Record<ToastTone, string> = {
  info: "border-ops-border",
  ok: "border-ops-ok/50",
  warn: "border-ops-warn/50",
  danger: "border-ops-danger/50",
};

const TONE_BADGE: Record<ToastTone, "muted" | "ok" | "warn" | "danger"> = {
  info: "muted",
  ok: "ok",
  warn: "warn",
  danger: "danger",
};

const TONE_LABEL: Record<ToastTone, string> = {
  info: "Info",
  ok: "Done",
  warn: "Notice",
  danger: "Error",
};

let toastSequence = 0;

function nextToastId(): string {
  toastSequence += 1;
  return `toast-${Date.now()}-${toastSequence}`;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef(new Map<string, number>());

  const dismiss = useCallback((id: string) => {
    const timer = timers.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timers.current.delete(id);
    }
    setToasts((current) => current.filter((toast) => toast.id !== id));
  }, []);

  const notify = useCallback(
    (message: string, options: NotifyOptions = {}) => {
      const id = nextToastId();
      setToasts((current) => [
        ...current.slice(-4),
        { id, message, tone: options.tone ?? "info" },
      ]);
      const timer = window.setTimeout(() => dismiss(id), options.duration ?? 6000);
      timers.current.set(id, timer);
      return id;
    },
    [dismiss],
  );

  const clear = useCallback(() => {
    for (const timer of timers.current.values()) {
      window.clearTimeout(timer);
    }
    timers.current.clear();
    setToasts([]);
  }, []);

  useEffect(() => {
    const active = timers.current;
    return () => {
      for (const timer of active.values()) {
        window.clearTimeout(timer);
      }
      active.clear();
    };
  }, []);

  const value = useMemo(
    () => ({ toasts, notify, dismiss, clear }),
    [toasts, notify, dismiss, clear],
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <ToastViewport />
    </ToastContext.Provider>
  );
}

function ToastViewport() {
  const { toasts, dismiss } = useToast();
  return (
    <div
      aria-live="polite"
      aria-relevant="additions text"
      className="pointer-events-none fixed inset-x-3 bottom-3 z-[60] flex flex-col items-end gap-2"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`pointer-events-auto flex w-full max-w-sm items-start gap-2 rounded-ops border bg-ops-surface p-3 text-sm shadow-xl ${TONE_CLASS[toast.tone]}`}
        >
          <Badge tone={TONE_BADGE[toast.tone]}>{TONE_LABEL[toast.tone]}</Badge>
          <p className="min-w-0 flex-1 break-words">{toast.message}</p>
          <button
            type="button"
            onClick={() => dismiss(toast.id)}
            aria-label={`Dismiss notification: ${toast.message}`}
            className="rounded px-1 text-xs text-ops-muted hover:text-ops-text"
          >
            Dismiss
          </button>
        </div>
      ))}
    </div>
  );
}

export function NotificationMenu() {
  const { toasts, dismiss, clear } = useToast();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointerDown = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    const timer = window.setTimeout(() => panelRef.current?.focus(), 0);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls="notification-panel"
        onClick={() => setOpen((current) => !current)}
        className="ops-control inline-flex h-9 items-center gap-1.5 rounded-ops border border-ops-border bg-ops-alt px-2 text-xs text-ops-muted hover:text-ops-text"
      >
        <BellIcon className="h-4 w-4" />
        <span className="sr-only sm:not-sr-only">Alerts</span>{" "}
        <span
          className={
            toasts.length > 0
              ? "min-w-[1.1rem] rounded-full border border-ops-border bg-ops-surface px-1 text-center text-[10px] font-semibold leading-4"
              : "sr-only"
          }
        >
          {toasts.length}
        </span>{" "}
        <span className="sr-only">recent notifications</span>
      </button>

      {open ? (
        <div
          ref={panelRef}
          id="notification-panel"
          role="dialog"
          aria-label="Recent notifications"
          tabIndex={-1}
          className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-1.5rem)] rounded-ops border border-ops-border bg-ops-surface p-3 shadow-2xl"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-sm font-semibold">Notifications</p>
            <Button
              size="sm"
              variant="ghost"
              onClick={clear}
              disabled={toasts.length === 0}
            >
              Clear all
            </Button>
          </div>
          {toasts.length === 0 ? (
            <p className="mt-2 text-sm text-ops-muted">No recent notifications.</p>
          ) : (
            <ul className="mt-2 space-y-2">
              {toasts.map((toast) => (
                <li
                  key={toast.id}
                  className="flex items-start gap-2 rounded-ops border border-ops-border bg-ops-alt p-2"
                >
                  <Badge tone={TONE_BADGE[toast.tone]}>{TONE_LABEL[toast.tone]}</Badge>
                  <p className="min-w-0 flex-1 break-words text-sm">{toast.message}</p>
                  <button
                    type="button"
                    onClick={() => dismiss(toast.id)}
                    aria-label={`Dismiss notification: ${toast.message}`}
                    className="rounded px-1 text-xs text-ops-muted hover:text-ops-text"
                  >
                    Dismiss
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </div>
  );
}
