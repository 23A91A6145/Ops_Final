import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { Kbd } from "./ui";
import { SHORTCUT_LABEL } from "../lib/navigation";

const SHORTCUTS: Array<{ keys: string; description: string }> = [
  { keys: SHORTCUT_LABEL, description: "Open or close the command palette" },
  { keys: "?", description: "Show this keyboard shortcut guide" },
  { keys: "Esc", description: "Close dialogs, menus, and the mobile drawer" },
  { keys: "↑ / ↓", description: "Move through palette commands or menus" },
  { keys: "Enter", description: "Run the highlighted command" },
  { keys: "Tab / Shift+Tab", description: "Move focus within dialogs and controls" },
  { keys: "← / →", description: "Resize the navigation rail when it is focused" },
];

export function ShortcutsDialog({ onClose }: { onClose: () => void }) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const restoreRef = useRef<Element | null>(null);

  useEffect(() => {
    restoreRef.current = document.activeElement;
    const timer = window.setTimeout(() => closeRef.current?.focus(), 0);
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("keydown", onKeyDown);
      if (restoreRef.current instanceof HTMLElement) {
        restoreRef.current.focus();
      }
    };
  }, [onClose]);

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 p-4 pt-[12vh]"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="shortcuts-title"
        className="ops-card w-full max-w-lg overflow-hidden shadow-2xl"
      >
        <div className="flex items-center justify-between gap-2 border-b border-ops-border px-4 py-3">
          <div>
            <h2 id="shortcuts-title" className="text-sm font-semibold">
              Keyboard shortcuts
            </h2>
            <p className="mt-0.5 text-xs text-ops-muted">Work without leaving the keyboard.</p>
          </div>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="rounded px-2 py-1 text-xs text-ops-muted hover:text-ops-text"
            aria-label="Close keyboard shortcuts"
          >
            Esc
          </button>
        </div>
        <div className="px-4 py-2">
          {SHORTCUTS.map((shortcut) => (
            <div key={shortcut.keys} className="ops-shortcut-row">
              <span>{shortcut.description}</span>
              <Kbd>{shortcut.keys}</Kbd>
            </div>
          ))}
        </div>
      </div>
    </div>,
    document.body,
  );
}
