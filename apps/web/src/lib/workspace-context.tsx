import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export interface WorkspaceSelection {
  projectId: string | null;
  projectName: string | null;
  root: string;
}

const STORAGE_KEY = "ops.workspace.selection";

const DEFAULT_SELECTION: WorkspaceSelection = {
  projectId: null,
  projectName: null,
  root: ".",
};

function readSelection(): WorkspaceSelection {
  if (typeof localStorage === "undefined") {
    return DEFAULT_SELECTION;
  }
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      return DEFAULT_SELECTION;
    }
    const parsed = JSON.parse(raw) as Partial<WorkspaceSelection>;
    return {
      projectId: typeof parsed.projectId === "string" ? parsed.projectId : null,
      projectName: typeof parsed.projectName === "string" ? parsed.projectName : null,
      root: typeof parsed.root === "string" && parsed.root ? parsed.root : ".",
    };
  } catch {
    return DEFAULT_SELECTION;
  }
}

interface WorkspaceContextValue {
  selection: WorkspaceSelection;
  selectProject: (selection: WorkspaceSelection) => void;
  clearProject: () => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue>({
  selection: DEFAULT_SELECTION,
  selectProject: () => undefined,
  clearProject: () => undefined,
});

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [selection, setSelection] = useState<WorkspaceSelection>(readSelection);

  useEffect(() => {
    const onStorage = (event: StorageEvent) => {
      if (event.key === STORAGE_KEY) {
        setSelection(readSelection());
      }
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const persist = useCallback((next: WorkspaceSelection) => {
    setSelection(next);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Storage can be unavailable in private windows; context still updates in memory.
    }
  }, []);

  const selectProject = useCallback(
    (next: WorkspaceSelection) => persist(next),
    [persist],
  );
  const clearProject = useCallback(() => persist(DEFAULT_SELECTION), [persist]);

  const value = useMemo(
    () => ({ selection, selectProject, clearProject }),
    [selection, selectProject, clearProject],
  );
  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspaceSelection(): WorkspaceContextValue {
  return useContext(WorkspaceContext);
}
