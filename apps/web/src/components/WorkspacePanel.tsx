import type {
  ApprovalRecord,
  GitStatus,
  WorkspaceChangeRecord,
  WorkspaceEntry,
  WorkspaceProjectInfo,
  WorkspaceSearchHit,
} from "@ops/contracts";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { api, ensureCsrf } from "../lib/api";
import { useWorkspaceSelection } from "../lib/workspace-context";
import { useToast } from "../lib/toast-context";
import type { EditorMarker } from "./MonacoEditor";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  Spinner,
  Tabs,
  TextInput,
} from "./ui";

const MonacoEditor = lazy(() =>
  import("./MonacoEditor").then((module) => ({ default: module.MonacoEditor })),
);

interface OpenFile {
  path: string;
  content: string;
  savedContent: string;
  language: string;
  binary: boolean;
  truncated: boolean;
  sha256: string;
  isNew: boolean;
}

interface Diagnostic extends EditorMarker {
  line: number;
  column: number;
  message: string;
  severity: "error" | "warning";
}

interface LastDiff {
  path: string;
  diff: string;
  label: string;
}

interface PendingGitApproval {
  operation: string;
  approval: ApprovalRecord;
  summary: string;
}

const LANGUAGE_BY_EXTENSION: Record<string, string> = {
  c: "c",
  cc: "cpp",
  cpp: "cpp",
  css: "css",
  go: "go",
  h: "c",
  hpp: "cpp",
  html: "html",
  java: "java",
  js: "javascript",
  jsx: "javascript",
  json: "json",
  md: "markdown",
  py: "python",
  rb: "ruby",
  rs: "rust",
  sh: "shell",
  sql: "sql",
  toml: "ini",
  ts: "typescript",
  tsx: "typescript",
  yml: "yaml",
  yaml: "yaml",
};

function languageFor(path: string): string {
  const extension = path.split(".").pop()?.toLowerCase() ?? "";
  return LANGUAGE_BY_EXTENSION[extension] ?? "plaintext";
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

function isConflictError(error: unknown): boolean {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as { status?: unknown }).status === 409
  );
}

function bytesToBase64(bytes: Uint8Array): string {
  const chunks: string[] = [];
  const chunkSize = 0x8000;
  for (let offset = 0; offset < bytes.length; offset += chunkSize) {
    chunks.push(String.fromCharCode(...bytes.subarray(offset, offset + chunkSize)));
  }
  return btoa(chunks.join(""));
}

function diagnosticsFor(path: string, content: string): Diagnostic[] {
  const diagnostics: Diagnostic[] = [];
  if (path.toLowerCase().endsWith(".json") && content.trim()) {
    try {
      JSON.parse(content);
    } catch (error) {
      const message = errorMessage(error);
      const positionMatch = /position (\d+)/i.exec(message);
      let line: number;
      let column: number;
      if (positionMatch?.[1]) {
        const position = Math.min(Number(positionMatch[1]), content.length);
        const before = content.slice(0, position);
        line = before.split("\n").length;
        column = position - before.lastIndexOf("\n");
      } else {
        const lineMatch = /line (\d+) column (\d+)/i.exec(message);
        line = Number(lineMatch?.[1] ?? 1);
        column = Number(lineMatch?.[2] ?? 1);
      }
      diagnostics.push({
        line,
        column,
        message: `JSON: ${message}`,
        severity: "error",
      });
    }
  }

  const lineStarts = [0];
  for (let index = 0; index < content.length; index += 1) {
    if (content[index] === "\n") {
      lineStarts.push(index + 1);
    }
  }
  const positionAt = (offset: number) => {
    let lineIndex = 0;
    while (lineIndex + 1 < lineStarts.length && lineStarts[lineIndex + 1]! <= offset) {
      lineIndex += 1;
    }
    return { line: lineIndex + 1, column: offset - lineStarts[lineIndex]! + 1 };
  };
  const pairs: Record<string, string> = { ")": "(", "]": "[", "}": "{" };
  const closers: Record<string, string> = { "(": ")", "[": "]", "{": "}" };
  const stack: Array<{ char: string; offset: number }> = [];
  let quote: string | null = null;
  let escaped = false;
  let inLineComment = false;
  for (let index = 0; index < content.length; index += 1) {
    const char = content[index]!;
    if (inLineComment) {
      if (char === "\n") {
        inLineComment = false;
      }
      continue;
    }
    if (quote) {
      if (escaped) {
        escaped = false;
      } else if (char === "\\") {
        escaped = true;
      } else if (char === quote) {
        quote = null;
      }
      continue;
    }
    if (char === "/" && content[index + 1] === "/") {
      inLineComment = true;
      index += 1;
      continue;
    }
    if (char === "#" && !path.toLowerCase().endsWith(".css")) {
      inLineComment = true;
      continue;
    }
    if (char === "'" || char === '"' || char === "`") {
      quote = char;
      continue;
    }
    if (closers[char]) {
      stack.push({ char, offset: index });
      continue;
    }
    if (pairs[char]) {
      const top = stack.pop();
      if (!top || top.char !== pairs[char]) {
        const position = positionAt(index);
        diagnostics.push({
          line: position.line,
          column: position.column,
          message: `Unexpected '${char}'`,
          severity: "error",
        });
      }
    }
  }
  for (const entry of stack.slice(0, 20)) {
    const position = positionAt(entry.offset);
    diagnostics.push({
      line: position.line,
      column: position.column,
      message: `Unclosed '${entry.char}' expects '${closers[entry.char]}'`,
      severity: "warning",
    });
  }
  if (quote) {
    diagnostics.push({
      line: lineStarts.length,
      column: 1,
      message: "Unterminated string literal",
      severity: "warning",
    });
  }
  return diagnostics;
}

function DiffBlock({ diff, label }: { diff: string; label: string }) {
  if (!diff) {
    return <p className="text-xs text-ops-muted">No diff recorded.</p>;
  }
  return (
    <div>
      <p className="mb-1 text-xs font-medium text-ops-muted">{label}</p>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px] leading-5">
        {diff}
      </pre>
    </div>
  );
}

function ChangesList({
  changes,
  busy,
  onRollback,
  onReadDiff,
}: {
  changes: WorkspaceChangeRecord[];
  busy: boolean;
  onRollback: (changeId: string) => void;
  onReadDiff?: (change: WorkspaceChangeRecord) => void;
}) {
  if (changes.length === 0) {
    return (
      <EmptyState
        title="No saved changes"
        description="Files saved from this workspace appear here with their unified diff and rollback action."
      />
    );
  }
  return (
    <ul className="space-y-2">
      {changes.map((change) => {
        const rolledBack = Boolean(change.rolled_back_at);
        return (
          <li key={change.change_id} className="rounded-ops border border-ops-border bg-ops-alt p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate font-mono text-xs">{change.path}</p>
                <p className="mt-0.5 text-[11px] text-ops-muted">
                  {change.action} · {change.created_at}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {rolledBack ? <Badge tone="muted">rolled back</Badge> : <Badge tone="ok">saved</Badge>}
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busy || rolledBack}
                  onClick={() => onRollback(change.change_id)}
                >
                  Roll back
                </Button>
                {onReadDiff ? (
                  <Button size="sm" variant="ghost" onClick={() => onReadDiff(change)}>
                    View diff
                  </Button>
                ) : null}
              </div>
            </div>
            {change.diff ? (
              <details className="mt-2">
                <summary className="cursor-pointer text-xs text-ops-accent">Show saved diff</summary>
                <div className="mt-2">
                  <DiffBlock diff={change.diff} label="Unified diff" />
                </div>
              </details>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function WorkspacePanel() {
  const { notify } = useToast();
  const { selection } = useWorkspaceSelection();
  const [rootInput, setRootInput] = useState(selection.root || ".");
  const [root, setRoot] = useState(selection.root || ".");
  const [project, setProject] = useState<WorkspaceProjectInfo | null>(null);
  const [tree, setTree] = useState<WorkspaceEntry[]>([]);
  const [changes, setChanges] = useState<WorkspaceChangeRecord[]>([]);
  const [gitStatus, setGitStatus] = useState<GitStatus | null>(null);
  const [gitDiff, setGitDiff] = useState<LastDiff | null>(null);
  const [branches, setBranches] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [conflict, setConflict] = useState(false);
  const [tab, setTab] = useState("files");

  const [openFiles, setOpenFiles] = useState<OpenFile[]>([]);
  const [activePath, setActivePath] = useState("");
  const [revealLine, setRevealLine] = useState<number | null>(null);
  const [lastDiff, setLastDiff] = useState<LastDiff | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchHits, setSearchHits] = useState<WorkspaceSearchHit[] | null>(null);
  const [newPath, setNewPath] = useState("");
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [uploadPath, setUploadPath] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadOverwrite, setUploadOverwrite] = useState(false);
  const [uploadInputKey, setUploadInputKey] = useState(0);

  const [command, setCommand] = useState("");
  const [terminal, setTerminal] = useState<{
    passed: boolean;
    summary: string;
    raw_tail: string;
    errors: string[];
    timed_out: boolean;
    unavailable: boolean;
    exit_code: number | null;
    duration_ms: number;
    command: string[];
  } | null>(null);

  const [commitMessage, setCommitMessage] = useState("");
  const [gitOutput, setGitOutput] = useState("");
  const [pendingApproval, setPendingApproval] = useState<PendingGitApproval | null>(null);
  const [cloneUrl, setCloneUrl] = useState("");
  const [cloneTarget, setCloneTarget] = useState("");
  const [cloneBranch, setCloneBranch] = useState("");
  const [cloneBranches, setCloneBranches] = useState<string[]>([]);

  const activeFile = openFiles.find((file) => file.path === activePath) ?? null;
  const diagnostics = useMemo(
    () => (activeFile ? diagnosticsFor(activeFile.path, activeFile.content) : []),
    [activeFile],
  );
  const markers = useMemo<EditorMarker[]>(
    () =>
      diagnostics.map((item) => ({
        line: item.line,
        column: item.column,
        message: item.message,
        severity: item.severity,
      })),
    [diagnostics],
  );
  const dirty = activeFile
    ? activeFile.isNew || activeFile.content !== activeFile.savedContent
    : false;

  const refreshOpenFiles = useCallback(
    async (targetRoot: string, paths: string[]) => {
      if (paths.length === 0) {
        return;
      }
      const results = await Promise.all(
        paths.map(async (path) => {
          try {
            return await api.workspaceFile(path, targetRoot);
          } catch {
            return null;
          }
        }),
      );
      const byPath = new Map(results.filter((item) => item !== null).map((item) => [item.path, item]));
      setOpenFiles((current) =>
        current.map((file) => {
          const loaded = byPath.get(file.path);
          if (!loaded) {
            return file;
          }
          return {
            ...file,
            content: loaded.content,
            savedContent: loaded.content,
            binary: loaded.binary,
            truncated: loaded.truncated,
            sha256: loaded.sha256,
            isNew: false,
          };
        }),
      );
    },
    [],
  );

  const loadWorkspace = useCallback(
    async (target: string) => {
      try {
        await ensureCsrf();
        setBusy(true);
        setError(null);
        const info = await api.workspaceProject(target);
        const resolvedRoot = info.root || target;
        const [treeResponse, changesResponse] = await Promise.all([
          api.workspaceTree({ root: resolvedRoot, path: ".", depth: 4 }),
          api.workspaceChanges({ root: resolvedRoot, limit: 50 }),
        ]);
        setProject(info);
        setGitStatus(info.git);
        setTree(treeResponse.entries);
        setChanges(changesResponse.changes);
        setRoot(resolvedRoot);
        setRootInput(resolvedRoot);
        setOpenFiles([]);
        setActivePath("");
        setLastDiff(null);
        setGitDiff(null);
        setSearchHits(null);
        setConflict(false);
        setPendingDelete(null);
        setNotice(`Opened ${resolvedRoot}`);
      } catch (caught) {
        setError(errorMessage(caught));
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  const refreshTree = useCallback(async (target = root) => {
    const response = await api.workspaceTree({ root: target, path: ".", depth: 4 });
    setTree(response.entries);
  }, [root]);

  const refreshChanges = useCallback(async (target = root) => {
    const response = await api.workspaceChanges({ root: target, limit: 50 });
    setChanges(response.changes);
  }, [root]);

  const refreshGit = useCallback(async (target = root) => {
    const status = await api.gitStatus(target);
    setGitStatus(status);
  }, [root]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadWorkspace(".");
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadWorkspace]);

  const openFile = useCallback(
    async (path: string, line: number | null = null) => {
      setError(null);
      setConflict(false);
      setPendingDelete(null);
      setRevealLine(line);
      const existing = openFiles.find((file) => file.path === path);
      if (existing) {
        setActivePath(path);
        return;
      }
      setBusyAction(`open:${path}`);
      try {
        const loaded = await api.workspaceFile(path, root);
        const file: OpenFile = {
          path: loaded.path,
          content: loaded.content,
          savedContent: loaded.content,
          language: languageFor(loaded.path),
          binary: loaded.binary,
          truncated: loaded.truncated,
          sha256: loaded.sha256,
          isNew: false,
        };
        setOpenFiles((current) => [...current.filter((item) => item.path !== file.path), file]);
        setActivePath(file.path);
      } catch (caught) {
        setError(errorMessage(caught));
      } finally {
        setBusyAction(null);
      }
    },
    [openFiles, root],
  );

  const closeFile = (path: string) => {
    setOpenFiles((current) => {
      const index = current.findIndex((file) => file.path === path);
      const next = current.filter((file) => file.path !== path);
      if (activePath === path) {
        const neighbour = next[Math.max(0, Math.min(index, next.length - 1))];
        setActivePath(neighbour?.path ?? "");
      }
      return next;
    });
  };

  const updateActiveContent = (content: string) => {
    setOpenFiles((current) =>
      current.map((file) => (file.path === activePath ? { ...file, content } : file)),
    );
  };

  const startNewFile = (event: FormEvent) => {
    event.preventDefault();
    const path = newPath.trim();
    if (!path) {
      return;
    }
    setError(null);
    setConflict(false);
    setPendingDelete(null);
    const existing = openFiles.find((file) => file.path === path);
    if (existing) {
      setActivePath(existing.path);
      setNewPath("");
      return;
    }
    const onDisk = tree.some((entry) => entry.path === path && !entry.is_dir);
    if (onDisk) {
      setNewPath("");
      void openFile(path);
      return;
    }
    setOpenFiles((current) => [
      ...current,
      {
        path,
        content: "",
        savedContent: "",
        language: languageFor(path),
        binary: false,
        truncated: false,
        sha256: "",
        isNew: true,
      },
    ]);
    setActivePath(path);
    setNewPath("");
    setLastDiff(null);
    setTab("files");
  };

  const reloadActiveFile = async () => {
    if (!activeFile) {
      return;
    }
    if (activeFile.isNew) {
      closeFile(activeFile.path);
      setConflict(false);
      setError(null);
      return;
    }
    setBusyAction(`reload:${activeFile.path}`);
    try {
      const loaded = await api.workspaceFile(activeFile.path, root);
      setOpenFiles((current) =>
        current.map((file) =>
          file.path === activeFile.path
            ? {
                ...file,
                content: loaded.content,
                savedContent: loaded.content,
                binary: loaded.binary,
                truncated: loaded.truncated,
                sha256: loaded.sha256,
                isNew: false,
              }
            : file,
        ),
      );
      setConflict(false);
      setError(null);
      setLastDiff(null);
      notify(`Reloaded ${loaded.path} from disk.`, { tone: "ok" });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const saveActiveFile = async () => {
    if (!activeFile || activeFile.binary || activeFile.truncated || !dirty) {
      return;
    }
    setError(null);
    setConflict(false);
    setBusyAction("save");
    try {
      await ensureCsrf();
      const response = await api.saveWorkspaceFile({
        root,
        path: activeFile.path,
        content: activeFile.content,
        expected_sha256: activeFile.isNew ? "" : activeFile.sha256,
      });
      setOpenFiles((current) =>
        current.map((file) =>
          file.path === activeFile.path
            ? {
                ...file,
                savedContent: file.content,
                sha256: response.after_sha256,
                isNew: false,
              }
            : file,
        ),
      );
      setLastDiff({
        path: response.path,
        diff: response.diff,
        label: `Saved ${response.path}`,
      });
      notify(`Saved ${response.path}`, { tone: "ok" });
      await Promise.all([refreshTree(), refreshChanges(), refreshGit()]);
    } catch (caught) {
      setConflict(isConflictError(caught));
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const deleteActiveFile = async () => {
    if (!activeFile || activeFile.isNew || activeFile.binary || pendingDelete !== activeFile.path) {
      return;
    }
    setError(null);
    setConflict(false);
    setBusyAction("delete");
    try {
      await ensureCsrf();
      const response = await api.deleteWorkspaceFile({
        root,
        path: activeFile.path,
        expected_sha256: activeFile.sha256,
      });
      const remaining = openFiles.filter((file) => file.path !== activeFile.path);
      setOpenFiles(remaining);
      setActivePath(remaining[0]?.path ?? "");
      setPendingDelete(null);
      setLastDiff({
        path: response.path,
        diff: response.diff,
        label: `Deleted ${response.path}`,
      });
      notify(`Deleted ${response.path}. Rollback is available in History.`, { tone: "ok" });
      await Promise.all([refreshTree(), refreshChanges(), refreshGit()]);
    } catch (caught) {
      setConflict(isConflictError(caught));
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const downloadActiveFile = async (file: OpenFile) => {
    if (file.isNew) {
      return;
    }
    setError(null);
    setBusyAction(`download:${file.path}`);
    try {
      const blob = await api.downloadWorkspaceFile(file.path, root);
      if (typeof URL.createObjectURL !== "function") {
        throw new Error("browser downloads are unavailable in this environment");
      }
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = file.path.split("/").pop() || "download";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
      notify(`Downloaded ${file.path}.`, { tone: "ok" });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const uploadWorkspaceFile = async (event: FormEvent) => {
    event.preventDefault();
    if (!uploadFile) {
      return;
    }
    const path = uploadPath.trim() || uploadFile.name;
    setError(null);
    setBusyAction("upload");
    try {
      await ensureCsrf();
      const bytes = new Uint8Array(await uploadFile.arrayBuffer());
      const response = await api.uploadWorkspaceFile({
        root,
        path,
        content_base64: bytesToBase64(bytes),
        overwrite: uploadOverwrite,
      });
      const loaded = await api.workspaceFile(response.path, root);
      const nextFile: OpenFile = {
        path: loaded.path,
        content: loaded.content,
        savedContent: loaded.content,
        language: languageFor(loaded.path),
        binary: loaded.binary,
        truncated: loaded.truncated,
        sha256: loaded.sha256,
        isNew: false,
      };
      setOpenFiles((current) => [
        ...current.filter((file) => file.path !== nextFile.path),
        nextFile,
      ]);
      setActivePath(nextFile.path);
      setUploadPath("");
      setUploadFile(null);
      setUploadOverwrite(false);
      setUploadInputKey((value) => value + 1);
      setLastDiff({
        path: response.path,
        diff: response.diff,
        label: `Uploaded ${response.path}`,
      });
      notify(`Uploaded ${response.path}`, { tone: "ok" });
      await Promise.all([refreshTree(), refreshChanges(), refreshGit()]);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const runSearch = async (event: FormEvent) => {
    event.preventDefault();
    if (!searchQuery.trim()) {
      return;
    }
    setError(null);
    setBusyAction("search");
    try {
      await ensureCsrf();
      const response = await api.searchWorkspace({ root, query: searchQuery.trim(), path: "." });
      setSearchHits(response.hits);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const runTerminal = async (event: FormEvent) => {
    event.preventDefault();
    if (!command.trim()) {
      return;
    }
    setError(null);
    setBusyAction("terminal");
    try {
      await ensureCsrf();
      const result = await api.runTerminal({ root, command: command.trim() });
      setTerminal(result);
      notify(result.passed ? "Command passed." : "Command did not pass.", {
        tone: result.passed ? "ok" : "danger",
      });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const loadGitDiff = async (path: string, staged = false) => {
    setError(null);
    setBusyAction(`diff:${path}`);
    try {
      const response = await api.gitDiff({ root, path, staged });
      setGitDiff({
        path,
        diff: response.diff,
        label: `${staged ? "Staged diff" : "Working tree diff"} · ${path}`,
      });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const stagePath = async (path: string) => {
    setError(null);
    setBusyAction(`stage:${path}`);
    try {
      await ensureCsrf();
      const status = await api.gitStage({ root, paths: [path] });
      setGitStatus(status);
      notify(`Staged ${path}`, { tone: "ok" });
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const commit = async (event: FormEvent) => {
    event.preventDefault();
    if (!commitMessage.trim()) {
      return;
    }
    setError(null);
    setBusyAction("commit");
    try {
      await ensureCsrf();
      const response = await api.gitCommit({ root, message: commitMessage.trim() });
      setGitStatus(response.status);
      setCommitMessage("");
      notify("Commit created.", { tone: "ok" });
      await Promise.all([refreshChanges(), refreshTree()]);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const loadBranches = async () => {
    setError(null);
    setBusyAction("branches");
    try {
      const response = await api.gitBranches({ root });
      setBranches(response.branches);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const loadCloneBranches = async () => {
    if (!cloneUrl.trim()) {
      return;
    }
    setError(null);
    setBusyAction("clone-branches");
    try {
      const response = await api.gitBranches({ url: cloneUrl.trim() });
      setCloneBranches(response.branches);
      setCloneBranch((current) =>
        current && response.branches.includes(current) ? current : (response.branches[0] ?? ""),
      );
      if (response.branches.length === 0) {
        setNotice("No remote branches found.");
      }
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const cloneRepository = async (event: FormEvent) => {
    event.preventDefault();
    if (!cloneUrl.trim() || !cloneTarget.trim()) {
      return;
    }
    setError(null);
    setBusyAction("clone");
    try {
      await ensureCsrf();
      const response = await api.gitClone({
        root,
        url: cloneUrl.trim(),
        target: cloneTarget.trim(),
        branch: cloneBranch || null,
      });
      setCloneUrl("");
      setCloneTarget("");
      setCloneBranch("");
      setCloneBranches([]);
      setTab("files");
      notify(`Imported repository at ${response.root}`, { tone: "ok" });
      await loadWorkspace(response.root);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const runGitOperation = async (operation: string, approvalId?: string) => {
    setError(null);
    setBusyAction(`git:${operation}`);
    try {
      await ensureCsrf();
      const response = await api.gitOperation({
        root,
        operation,
        approval_id: approvalId ?? null,
      });
      if (!response.executed && response.approval) {
        setPendingApproval({
          operation,
          approval: response.approval,
          summary: response.summary || `Approve Git ${operation}`,
        });
        setNotice(`Approval ${response.approval.id} created for Git ${operation}.`);
        return;
      }
      setPendingApproval(null);
      setGitOutput(response.result?.output ?? "Operation completed.");
      if (response.result?.status) {
        setGitStatus(response.result.status);
      } else {
        await refreshGit();
      }
      notify(`Git ${operation} completed.`, { tone: "ok" });
      await Promise.all([refreshTree(), refreshChanges()]);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const decideGitApproval = async (decision: "approve" | "reject") => {
    if (!pendingApproval) {
      return;
    }
    setError(null);
    setBusyAction(`approval:${decision}`);
    try {
      await ensureCsrf();
      await api.decideApproval(pendingApproval.approval.id, { decision });
      if (decision === "reject") {
        notify(`Rejected Git ${pendingApproval.operation}.`, { tone: "info" });
        setPendingApproval(null);
        await refreshChanges();
        return;
      }
      const operation = pendingApproval.operation;
      const approvalId = pendingApproval.approval.id;
      setPendingApproval(null);
      await runGitOperation(operation, approvalId);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const rollback = async (changeId: string) => {
    setError(null);
    setBusyAction(`rollback:${changeId}`);
    try {
      await ensureCsrf();
      const response = await api.rollbackWorkspace({ root, change_id: changeId });
      setLastDiff({
        path: response.path,
        diff: response.diff,
        label: `Rolled back ${response.path}`,
      });
      notify(`Rolled back ${response.path}.`, { tone: "ok" });
      await Promise.all([
        refreshTree(),
        refreshChanges(),
        refreshGit(),
        refreshOpenFiles(root, openFiles.map((file) => file.path)),
      ]);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setBusyAction(null);
    }
  };

  const innerTabs = [
    { id: "files", label: "Files" },
    { id: "git", label: "Git" },
    { id: "terminal", label: "Terminal" },
    { id: "history", label: "History" },
  ];

  return (
    <div className="space-y-4">
      <Card
        title="Workspace tools"
        description="Open a project inside the configured workspace, edit with Monaco, run allow-listed commands, and manage Git safely."
        actions={
          <div className="flex flex-wrap items-end gap-2">
            <TextInput
              aria-label="Project root"
              value={rootInput}
              onChange={(event) => setRootInput(event.target.value)}
              placeholder="Project root (for example . or demo)"
              className="w-56"
            />
            <Button
              size="sm"
              variant="primary"
              disabled={busy}
              onClick={() => void loadWorkspace(rootInput.trim() || ".")}
            >
              {busy ? "Opening…" : "Open project"}
            </Button>
          </div>
        }
      >
        {project ? (
          <div className="flex flex-wrap gap-2">
            {project.valid ? <Badge tone="ok">valid root</Badge> : <Badge tone="danger">invalid root</Badge>}
            <Badge>{project.root}</Badge>
            {project.languages.map((language) => (
              <Badge key={language} tone="accent">
                {language}
              </Badge>
            ))}
            {project.frameworks.map((framework) => (
              <Badge key={framework} tone="warn">
                {framework}
              </Badge>
            ))}
            {project.ignore_files.map((file) => (
              <Badge key={file} tone="muted">
                {file}
              </Badge>
            ))}
          </div>
        ) : busy ? (
          <Spinner label="Inspecting project…" />
        ) : null}
      </Card>

      {error ? (
        <Callout tone="danger" title="Workspace request failed">
          {error}
        </Callout>
      ) : null}
      {conflict && activeFile ? (
        <div>
          <Button
            size="sm"
            variant="secondary"
            disabled={Boolean(busyAction)}
            onClick={() => void reloadActiveFile()}
          >
            {activeFile.isNew ? "Discard new file" : "Reload from disk"}
          </Button>
        </div>
      ) : null}
      {notice ? <Callout tone="accent">{notice}</Callout> : null}

      <Tabs label="Workspace tools" value={tab} onChange={setTab} idPrefix="workspace" items={innerTabs} />

      <div
        role="tabpanel"
        id="workspace-panel-files"
        aria-labelledby="workspace-tab-files"
        hidden={tab !== "files"}
      >
        <div className="grid gap-4 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]">
          <Card title="Files" description="Tree respects .gitignore and .opsignore.">
            <Button
              size="sm"
              variant="secondary"
              disabled={busy}
              onClick={() => void refreshTree()}
            >
              Refresh tree
            </Button>
            <div className="mt-3 max-h-56 overflow-auto" aria-label="Project files">
              {tree.length === 0 ? (
                <p className="text-xs text-ops-muted">No visible files.</p>
              ) : (
                tree.map((entry) => {
                  const depth = Math.max(0, entry.path.split("/").length - 1);
                  const name = entry.path.split("/").pop() || entry.path;
                  return (
                    <div
                      key={entry.path}
                      className="flex w-full items-center justify-between gap-2 rounded font-mono text-[11px] text-ops-muted hover:bg-ops-alt"
                    >
                      <button
                        type="button"
                        disabled={entry.is_dir}
                        onClick={() => void openFile(entry.path)}
                        style={{ paddingLeft: `${depth * 12 + 8}px` }}
                        className={`flex min-w-0 flex-1 items-center truncate px-2 py-1 text-left ${
                          activePath === entry.path
                            ? "text-ops-accent"
                            : "hover:text-ops-text"
                        } ${entry.is_dir ? "cursor-default opacity-75" : ""}`}
                      >
                        {entry.is_dir ? "▸ " : ""}
                        {name}
                      </button>
                      {entry.is_dir ? null : <span className="shrink-0 pr-2">{entry.size} B</span>}
                    </div>
                  );
                })
              )}
            </div>

            <form
              onSubmit={startNewFile}
              className="mt-3 flex flex-wrap items-end gap-2 border-t border-ops-border pt-3"
            >
              <TextInput
                aria-label="New file path"
                placeholder="New file path"
                value={newPath}
                onChange={(event) => setNewPath(event.target.value)}
                className="min-w-[9rem] flex-1"
              />
              <Button size="sm" variant="secondary" type="submit" disabled={!newPath.trim()}>
                New file
              </Button>
            </form>

            <form
              onSubmit={(event) => void uploadWorkspaceFile(event)}
              className="mt-3 space-y-2 border-t border-ops-border pt-3"
            >
              <p className="text-xs font-medium text-ops-muted">Upload text file</p>
              <input
                key={uploadInputKey}
                type="file"
                aria-label="Upload file"
                onChange={(event) => {
                  const selected = event.target.files?.[0] ?? null;
                  setUploadFile(selected);
                  if (selected && !uploadPath.trim()) {
                    setUploadPath(selected.name);
                  }
                }}
                className="block w-full text-xs text-ops-muted file:mr-2 file:rounded-ops file:border file:border-ops-border file:bg-ops-alt file:px-2 file:py-1 file:text-xs file:text-ops-text"
              />
              <TextInput
                aria-label="Upload destination"
                placeholder="Destination path"
                value={uploadPath}
                onChange={(event) => setUploadPath(event.target.value)}
              />
              <label className="flex items-center gap-2 text-xs text-ops-muted">
                <input
                  type="checkbox"
                  checked={uploadOverwrite}
                  onChange={(event) => setUploadOverwrite(event.target.checked)}
                />
                Overwrite existing file
              </label>
              <Button
                size="sm"
                variant="secondary"
                type="submit"
                disabled={!uploadFile || busyAction === "upload"}
              >
                {busyAction === "upload" ? "Uploading…" : "Upload"}
              </Button>
              <p className="text-[11px] text-ops-muted">
                UTF-8 text up to 1 MB. Binary files are download-only; existing files require overwrite.
              </p>
            </form>

            <form onSubmit={(event) => void runSearch(event)} className="mt-4 space-y-2 border-t border-ops-border pt-3">
              <TextInput
                aria-label="Search workspace"
                placeholder="Search text in files"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
              />
              <Button size="sm" variant="secondary" type="submit" disabled={busyAction === "search"}>
                {busyAction === "search" ? "Searching…" : "Search"}
              </Button>
              {searchHits ? (
                <div className="max-h-56 space-y-1 overflow-auto" aria-label="Search results">
                  {searchHits.length === 0 ? (
                    <p className="text-xs text-ops-muted">No matches.</p>
                  ) : (
                    searchHits.map((hit, index) => (
                      <button
                        key={`${hit.path}:${hit.line}:${index}`}
                        type="button"
                        onClick={() => void openFile(hit.path, hit.line)}
                        className="block w-full rounded border border-ops-border bg-ops-alt p-1.5 text-left text-[11px] hover:border-ops-accent"
                      >
                        <span className="font-mono text-ops-accent">
                          {hit.path}:{hit.line}
                        </span>
                        <span className="mt-0.5 block truncate text-ops-muted">{hit.text}</span>
                      </button>
                    ))
                  )}
                </div>
              ) : null}
            </form>
          </Card>

          <Card title="Editor" description="Monaco tabs with diagnostics, save diff, and rollback history.">
            {openFiles.length > 0 ? (
              <div className="mb-2 flex flex-wrap gap-1" role="tablist" aria-label="Open files">
                {openFiles.map((file) => {
                  const fileDirty = file.isNew || file.content !== file.savedContent;
                  return (
                    <div
                      key={file.path}
                      className={`flex items-center rounded-t-ops border border-b-0 border-ops-border px-2 py-1 text-xs ${
                        activePath === file.path ? "bg-ops-alt text-ops-text" : "text-ops-muted"
                      }`}
                    >
                      <button
                        type="button"
                        role="tab"
                        aria-selected={activePath === file.path}
                        onClick={() => setActivePath(file.path)}
                        className="font-mono"
                      >
                        {file.path}
                        {fileDirty ? " •" : ""}
                      </button>
                      <button
                        type="button"
                        aria-label={`Close ${file.path}`}
                        onClick={() => closeFile(file.path)}
                        className="ml-2 px-1 text-ops-muted hover:text-ops-text"
                      >
                        ×
                      </button>
                    </div>
                  );
                })}
              </div>
            ) : null}

            {!activeFile ? (
              <EmptyState
                title="Open a file"
                description="Select a file from the tree or search results to edit it. Writes stay inside the workspace root and are recorded for rollback."
              />
            ) : busyAction === `open:${activeFile.path}` ? (
              <Spinner label="Loading file…" />
            ) : activeFile.binary ? (
              <div className="space-y-3">
                <Callout tone="warn" title="Binary file">
                  Binary files cannot be edited or uploaded in the text workspace. They can be downloaded
                  up to the download cap.
                </Callout>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={busyAction === `download:${activeFile.path}`}
                  onClick={() => void downloadActiveFile(activeFile)}
                >
                  Download file
                </Button>
              </div>
            ) : (
              <>
                <div className="mb-2 flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs">{activeFile.path}</span>
                  {activeFile.isNew ? (
                    <Badge tone="warn">new file</Badge>
                  ) : dirty ? (
                    <Badge tone="warn">unsaved</Badge>
                  ) : (
                    <Badge tone="ok">saved</Badge>
                  )}
                  {activeFile.truncated ? <Badge tone="danger">truncated</Badge> : null}
                  {diagnostics.length > 0 ? (
                    <Badge tone="danger">{diagnostics.length} diagnostic(s)</Badge>
                  ) : (
                    <Badge tone="ok">no diagnostics</Badge>
                  )}
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={!dirty || busyAction === "save" || activeFile.truncated}
                    onClick={() => void saveActiveFile()}
                  >
                    {busyAction === "save" ? "Saving…" : "Save file"}
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={activeFile.isNew || busyAction === `download:${activeFile.path}`}
                    onClick={() => void downloadActiveFile(activeFile)}
                  >
                    Download file
                  </Button>
                  {!activeFile.isNew ? (
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={activeFile.binary || Boolean(busyAction)}
                      onClick={() => setPendingDelete(activeFile.path)}
                    >
                      Delete file
                    </Button>
                  ) : null}
                </div>
                {pendingDelete === activeFile.path ? (
                  <Callout tone="warn" title="Delete file?">
                    <p>
                      {activeFile.path} will be removed from disk. The change is recorded in History
                      for digest-checked rollback.
                    </p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="danger"
                        disabled={busyAction === "delete"}
                        onClick={() => void deleteActiveFile()}
                      >
                        {busyAction === "delete" ? "Deleting…" : "Confirm delete"}
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busyAction === "delete"}
                        onClick={() => setPendingDelete(null)}
                      >
                        Cancel
                      </Button>
                    </div>
                  </Callout>
                ) : null}
                {activeFile.truncated ? (
                  <Callout tone="warn">
                    This file exceeded the read cap. Saving is disabled so the editor cannot overwrite unseen content.
                  </Callout>
                ) : null}
                <Suspense fallback={<Spinner label="Loading Monaco editor…" />}>
                  <MonacoEditor
                    path={activeFile.path}
                    value={activeFile.content}
                    language={activeFile.language}
                    onChange={updateActiveContent}
                    markers={markers}
                    revealLine={revealLine}
                    height="380px"
                  />
                </Suspense>
                <div className="mt-3">
                  {diagnostics.length === 0 ? (
                    <p className="text-xs text-ops-muted">Diagnostics: none.</p>
                  ) : (
                    <ul className="max-h-32 space-y-1 overflow-auto text-xs" aria-label="Diagnostics">
                      {diagnostics.map((item, index) => (
                        <li
                          key={`${item.line}:${item.column}:${index}`}
                          className={item.severity === "error" ? "text-ops-danger" : "text-ops-warn"}
                        >
                          <span className="font-mono">
                            {item.line}:{item.column}
                          </span>{" "}
                          {item.message}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                {lastDiff ? (
                  <div className="mt-3">
                    <DiffBlock diff={lastDiff.diff} label={lastDiff.label} />
                  </div>
                ) : null}
              </>
            )}
          </Card>
        </div>
      </div>

      <div
        role="tabpanel"
        id="workspace-panel-git"
        aria-labelledby="workspace-tab-git"
        hidden={tab !== "git"}
      >
        <div className="grid gap-4 lg:grid-cols-2">
          <Card
            title="Git status"
            description={gitStatus?.repository ? `Branch ${gitStatus.branch || "(detached)"}` : "Not a Git repository"}
            actions={
              <div className="flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" onClick={() => void refreshGit()}>
                  Refresh
                </Button>
                <Button size="sm" variant="secondary" onClick={() => void loadBranches()}>
                  Branches
                </Button>
              </div>
            }
          >
            {!gitStatus ? (
              <Spinner label="Loading Git status…" />
            ) : !gitStatus.repository ? (
              <Callout tone="warn" title="Git unavailable">
                {gitStatus.reason || "Open a Git repository root to use Git tools."}
              </Callout>
            ) : (
              <>
                {branches.length > 0 ? (
                  <div className="mb-2 flex flex-wrap gap-1">
                    {branches.map((branch) => (
                      <Badge key={branch} tone={branch === gitStatus.branch ? "accent" : "muted"}>
                        {branch}
                      </Badge>
                    ))}
                  </div>
                ) : null}
                {gitStatus.clean ? (
                  <p className="text-sm text-ops-ok">Working tree clean.</p>
                ) : (
                  <ul className="space-y-1">
                    {gitStatus.changes.map((change) => (
                      <li
                        key={change.path}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-ops-border bg-ops-alt px-2 py-1.5"
                      >
                        <span className="min-w-0 truncate font-mono text-xs">
                          <Badge tone={change.untracked ? "warn" : "accent"}>{change.status}</Badge>{" "}
                          {change.path}
                        </span>
                        <span className="flex gap-1">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => void loadGitDiff(change.path, change.staged)}
                          >
                            Diff
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={change.staged || busyAction === `stage:${change.path}`}
                            onClick={() => void stagePath(change.path)}
                          >
                            {change.staged ? "Staged" : "Stage"}
                          </Button>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}

                <form onSubmit={(event) => void commit(event)} className="mt-3 flex flex-wrap items-end gap-2">
                  <TextInput
                    aria-label="Commit message"
                    placeholder="Commit message"
                    value={commitMessage}
                    onChange={(event) => setCommitMessage(event.target.value)}
                    className="min-w-[12rem] flex-1"
                  />
                  <Button
                    size="sm"
                    variant="primary"
                    type="submit"
                    disabled={busyAction === "commit" || !commitMessage.trim()}
                  >
                    Commit
                  </Button>
                </form>

                {gitDiff ? (
                  <div className="mt-3">
                    <DiffBlock diff={gitDiff.diff} label={gitDiff.label} />
                  </div>
                ) : null}
              </>
            )}
          </Card>

          <div className="space-y-4">
            <Card title="Guarded Git operations" description="Destructive and remote operations require an explicit approval record.">
              <div className="flex flex-wrap gap-2">
                {["reset", "clean", "push", "pull"].map((operation) => (
                  <Button
                    key={operation}
                    size="sm"
                    variant="danger"
                    disabled={!gitStatus?.repository || Boolean(busyAction)}
                    onClick={() => void runGitOperation(operation)}
                  >
                    {`git ${operation}`}
                  </Button>
                ))}
              </div>
              {pendingApproval ? (
                <div className="mt-3 rounded-ops border border-ops-warn/40 bg-ops-warn/5 p-3">
                  <p className="text-sm font-medium">Approval required: {pendingApproval.operation}</p>
                  <p className="mt-1 text-xs text-ops-muted">{pendingApproval.summary}</p>
                  <p className="mt-1 font-mono text-[11px]">{pendingApproval.approval.id}</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      variant="primary"
                      disabled={Boolean(busyAction)}
                      onClick={() => void decideGitApproval("approve")}
                    >
                      Approve &amp; run
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={Boolean(busyAction)}
                      onClick={() => void decideGitApproval("reject")}
                    >
                      Reject
                    </Button>
                  </div>
                </div>
              ) : null}
              {gitOutput ? (
                <pre className="mt-3 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px]">
                  {gitOutput}
                </pre>
              ) : null}
            </Card>

            <Card title="Import repository" description="Clone over https:// or file:// into a subdirectory of the workspace.">
              <form onSubmit={(event) => void cloneRepository(event)} className="space-y-2">
                <TextInput
                  aria-label="Repository URL"
                  placeholder="https://host/repo.git or file:///path/repo"
                  value={cloneUrl}
                  onChange={(event) => setCloneUrl(event.target.value)}
                />
                <div className="flex flex-wrap gap-2">
                  <TextInput
                    aria-label="Clone target folder"
                    placeholder="Target subfolder"
                    value={cloneTarget}
                    onChange={(event) => setCloneTarget(event.target.value)}
                    className="min-w-[10rem] flex-1"
                  />
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={!cloneUrl.trim() || busyAction === "clone-branches"}
                    onClick={() => void loadCloneBranches()}
                  >
                    Load branches
                  </Button>
                </div>
                <select
                  aria-label="Clone branch"
                  value={cloneBranch}
                  onChange={(event) => setCloneBranch(event.target.value)}
                  className="w-full rounded-ops border border-ops-border bg-ops-alt px-3 py-2 text-sm text-ops-text"
                >
                  <option value="">Default branch</option>
                  {cloneBranches.map((branch) => (
                    <option key={branch} value={branch}>
                      {branch}
                    </option>
                  ))}
                </select>
                <Button
                  size="sm"
                  variant="primary"
                  type="submit"
                  disabled={!cloneUrl.trim() || !cloneTarget.trim() || busyAction === "clone"}
                >
                  {busyAction === "clone" ? "Cloning…" : "Import repository"}
                </Button>
              </form>
            </Card>
          </div>
        </div>
      </div>

      <div
        role="tabpanel"
        id="workspace-panel-terminal"
        aria-labelledby="workspace-tab-terminal"
        hidden={tab !== "terminal"}
      >
        <Card
          title="Terminal"
          description="Commands run through the verifier allow-list with a timeout and output cap. Shell metacharacters are rejected."
        >
          <form onSubmit={(event) => void runTerminal(event)} className="flex flex-wrap items-end gap-2">
            <TextInput
              aria-label="Terminal command"
              placeholder="python -m pytest -q"
              value={command}
              onChange={(event) => setCommand(event.target.value)}
              className="min-w-[16rem] flex-1 font-mono"
            />
            <Button
              size="sm"
              variant="primary"
              type="submit"
              disabled={!command.trim() || busyAction === "terminal"}
            >
              {busyAction === "terminal" ? "Running…" : "Run command"}
            </Button>
          </form>
          {terminal ? (
            <div className="mt-3 space-y-2">
              <div className="flex flex-wrap gap-2">
                {terminal.passed ? <Badge tone="ok">passed</Badge> : <Badge tone="danger">failed</Badge>}
                {terminal.timed_out ? <Badge tone="danger">timed out</Badge> : null}
                {terminal.unavailable ? <Badge tone="warn">unavailable</Badge> : null}
                <Badge>exit {terminal.exit_code ?? "—"}</Badge>
                <Badge>{terminal.duration_ms} ms</Badge>
              </div>
              <p className="text-sm">{terminal.summary}</p>
              {terminal.errors.length > 0 ? (
                <ul className="space-y-1 text-xs text-ops-danger" aria-label="Command errors">
                  {terminal.errors.map((item, index) => (
                    <li key={index}>{item}</li>
                  ))}
                </ul>
              ) : null}
              <p className="font-mono text-[11px] text-ops-muted">{terminal.command.join(" ")}</p>
              <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px]">
                {terminal.raw_tail || "(no output)"}
              </pre>
            </div>
          ) : null}
        </Card>
      </div>

      <div
        role="tabpanel"
        id="workspace-panel-history"
        aria-labelledby="workspace-tab-history"
        hidden={tab !== "history"}
      >
        <Card
          title="History & rollback"
          description="Every save is recorded with its unified diff. Rollback overwrites only when the file still matches the saved digest."
          actions={
            <Button size="sm" variant="secondary" onClick={() => void refreshChanges()}>
              Refresh history
            </Button>
          }
        >
          {lastDiff ? (
            <div className="mb-3">
              <DiffBlock diff={lastDiff.diff} label={lastDiff.label} />
            </div>
          ) : null}
          <ChangesList
            changes={changes}
            busy={Boolean(busyAction)}
            onRollback={(changeId) => void rollback(changeId)}
            onReadDiff={(change) =>
              setLastDiff({ path: change.path, diff: change.diff, label: `Saved ${change.path}` })
            }
          />
        </Card>
      </div>
    </div>
  );
}
