import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import { Link } from "react-router-dom";
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";
import { ChevronDownIcon, UserIcon } from "./icons";
import { Badge, Button } from "./ui";

export function UserMenu() {
  const queryClient = useQueryClient();
  const { notify } = useToast();
  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  const logout = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      await api.logout();
      return api.authStatus();
    },
    onSuccess: (status) => {
      queryClient.setQueryData(queryKeys.auth, status);
      setOpen(false);
      notify("Signed out of this browser session.", { tone: "ok" });
    },
    onError: (error) => {
      notify(error instanceof Error ? error.message : "Sign out failed.", { tone: "danger" });
    },
  });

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
    const timer = window.setTimeout(() => {
      panelRef.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const onMenuKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
      return;
    }
    const items = Array.from(
      panelRef.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([disabled])') ?? [],
    );
    if (items.length === 0) {
      return;
    }
    event.preventDefault();
    const index = items.indexOf(document.activeElement as HTMLElement);
    let next = 0;
    if (event.key === "ArrowDown") {
      next = index < 0 ? 0 : (index + 1) % items.length;
    } else if (event.key === "ArrowUp") {
      next = index <= 0 ? items.length - 1 : index - 1;
    } else if (event.key === "End") {
      next = items.length - 1;
    }
    items[next]?.focus();
  };

  const user = auth.data?.user ?? null;
  if (!auth.data?.signed_in || !user) {
    return (
      <Link
        to="/onboarding"
        className="ops-control inline-flex h-9 items-center rounded-ops border border-ops-border bg-ops-alt px-2.5 text-xs text-ops-muted hover:text-ops-text"
      >
        Sign in
      </Link>
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls="account-menu"
        aria-label={`Account menu for ${user.email}`}
        onClick={() => setOpen((current) => !current)}
        className="ops-control flex h-9 max-w-[11rem] items-center gap-1.5 rounded-ops border border-ops-border bg-ops-alt px-2 text-xs text-ops-muted hover:text-ops-text sm:px-2.5"
      >
        <UserIcon className="h-4 w-4" />
        <span className="hidden truncate sm:inline">{user.email}</span>
        <ChevronDownIcon className="hidden h-3.5 w-3.5 sm:block" />
      </button>

      {open ? (
        <div
          ref={panelRef}
          id="account-menu"
          role="menu"
          aria-label="Account menu"
          onKeyDown={onMenuKeyDown}
          className="absolute right-0 z-50 mt-2 w-64 rounded-ops border border-ops-border bg-ops-surface p-2 shadow-2xl"
        >
          <div role="none" className="border-b border-ops-border px-2 py-2">
            <p className="truncate text-sm font-medium">{user.email}</p>
            <p className="mt-1 flex items-center gap-2 text-xs text-ops-muted">
              <Badge tone={user.role === "owner" ? "accent" : "muted"}>{user.role}</Badge>
              <span className="truncate font-mono">{user.workspace_id ?? "workspace"}</span>
            </p>
          </div>
          <Link
            role="menuitem"
            to="/onboarding"
            onClick={() => setOpen(false)}
            className="mt-1 block rounded-ops px-2 py-1.5 text-sm hover:bg-ops-alt"
          >
            Account and members
          </Link>
          <Link
            role="menuitem"
            to="/settings"
            onClick={() => setOpen(false)}
            className="block rounded-ops px-2 py-1.5 text-sm hover:bg-ops-alt"
          >
            Appearance settings
          </Link>
          <Button
            role="menuitem"
            variant="ghost"
            size="sm"
            className="mt-1 w-full justify-start"
            onClick={() => logout.mutate()}
            disabled={logout.isPending}
          >
            {logout.isPending ? "Signing out…" : "Sign out"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
