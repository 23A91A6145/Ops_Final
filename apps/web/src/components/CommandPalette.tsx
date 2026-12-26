import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { createPortal } from "react-dom";
import { Kbd } from "./ui";
import { scoreCommand, useCommands, type Command } from "../lib/commands";

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const commands = useCommands();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const restoreRef = useRef<Element | null>(null);

  const filtered = useMemo(() => {
    const hasQuery = query.trim().length > 0;
    const candidates = hasQuery
      ? commands
      : commands.filter((command) => command.group === "Navigate");
    return candidates
      .map((command) => ({ command, score: scoreCommand(query, command) }))
      .filter((entry) => entry.score > 0)
      .sort((a, b) => b.score - a.score || a.command.label.localeCompare(b.command.label))
      .slice(0, 24)
      .map((entry) => entry.command);
  }, [commands, query]);

  const current = filtered.length === 0 ? 0 : Math.min(active, filtered.length - 1);

  useEffect(() => {
    restoreRef.current = document.activeElement;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => {
      window.clearTimeout(timer);
      if (restoreRef.current instanceof HTMLElement) {
        restoreRef.current.focus();
      }
    };
  }, []);

  const run = (command: Command | undefined) => {
    if (!command) {
      return;
    }
    command.run();
    onClose();
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(filtered.length === 0 ? 0 : (current + 1) % filtered.length);
      return;
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(filtered.length === 0 ? 0 : (current - 1 + filtered.length) % filtered.length);
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      run(filtered[current]);
      return;
    }
    if (event.key === "Tab") {
      if (event.shiftKey && document.activeElement === inputRef.current) {
        event.preventDefault();
        closeRef.current?.focus();
      } else if (!event.shiftKey && document.activeElement === closeRef.current) {
        event.preventDefault();
        inputRef.current?.focus();
      }
    }
  };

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
        aria-labelledby="command-palette-title"
        className="ops-card w-full max-w-xl overflow-hidden shadow-2xl"
        onKeyDown={onKeyDown}
      >
        <div className="flex items-center justify-between gap-2 border-b border-ops-border px-4 py-2">
          <h2 id="command-palette-title" className="text-xs font-semibold uppercase tracking-wide text-ops-muted">
            Command palette
          </h2>
          <button
            ref={closeRef}
            type="button"
            onClick={onClose}
            className="rounded px-2 py-1 text-xs text-ops-muted hover:text-ops-text"
          >
            Esc
          </button>
        </div>
        <div className="border-b border-ops-border p-3">
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setActive(0);
            }}
            role="combobox"
            aria-expanded="true"
            aria-controls="command-palette-list"
            aria-autocomplete="list"
            aria-label="Search commands"
            aria-activedescendant={filtered[current] ? `command-option-${filtered[current].id}` : undefined}
            placeholder="Search routes, themes, actions…"
            className="w-full rounded-ops border border-ops-border bg-ops-alt px-3 py-2 text-sm placeholder:text-ops-muted focus:border-ops-accent"
          />
        </div>
        <ul id="command-palette-list" role="listbox" aria-label="Commands" className="max-h-80 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <li className="px-3 py-6 text-center text-sm text-ops-muted">No matching commands</li>
          ) : (
            filtered.map((command, index) => (
              <li key={command.id} role="presentation">
                <button
                  id={`command-option-${command.id}`}
                  role="option"
                  type="button"
                  aria-selected={index === current}
                  tabIndex={-1}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => run(command)}
                  className={`flex w-full items-center justify-between gap-3 rounded-ops px-3 py-2 text-left text-sm ${
                    index === current ? "bg-ops-accent text-ops-accent-text" : "text-ops-text"
                  }`}
                >
                  <span className="min-w-0">
                    <span className="block truncate">{command.label}</span>
                    <span
                      className={`block truncate text-xs ${
                        index === current ? "text-ops-accent-text/80" : "text-ops-muted"
                      }`}
                    >
                      {command.group}
                      {command.hint ? ` · ${command.hint}` : ""}
                    </span>
                  </span>
                  {index === current ? <Kbd>↵</Kbd> : null}
                </button>
              </li>
            ))
          )}
        </ul>
      </div>
    </div>,
    document.body,
  );
}
