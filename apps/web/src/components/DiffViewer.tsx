import { useMemo, useState } from "react";
import { Badge, Button, Callout, EmptyState, Spinner } from "./ui";
import {
  highlightTokens,
  languageForPath,
  parseUnifiedDiff,
  summarizeDiff,
  type DiffFile,
  type DiffLine,
} from "../lib/diff";

export type DiffStatus = "proposed" | "approved" | "applied";
export type FileDecision = "accepted" | "rejected";

export interface DiffViewerProps {
  diff: string;
  status?: DiffStatus;
  title?: string;
  loading?: boolean;
  error?: string | null;
  emptyMessage?: string;
  defaultMode?: "unified" | "side-by-side";
  collapseThreshold?: number;
  onOpenFile?: (path: string) => void;
  fileDecisions?: Record<string, FileDecision>;
  onFileDecision?: (path: string, decision: FileDecision) => void;
  decidingFile?: string | null;
}

const STATUS_TONE: Record<DiffStatus, "warn" | "accent" | "ok"> = {
  proposed: "warn",
  approved: "accent",
  applied: "ok",
};

function LineContent({ line, path }: { line: DiffLine; path: string }) {
  const language = languageForPath(path);
  const indicator = line.kind === "added" ? "+" : line.kind === "removed" ? "-" : " ";
  return (
    <>
      <span className="diff-line-num" aria-hidden="true">
        {line.oldNumber ?? ""}
      </span>
      <span className="diff-line-num" aria-hidden="true">
        {line.newNumber ?? ""}
      </span>
      <span className="diff-indicator" aria-hidden="true">
        {indicator}
      </span>
      <span className="diff-line-text">
        {highlightTokens(line.text, language).map((token, index) => (
          <span key={`${index}-${token.text.slice(0, 4)}`} className={`diff-token diff-token-${token.kind}`}>
            {token.text}
          </span>
        ))}
      </span>
    </>
  );
}

function DiffLineRow({ line, path, side }: { line: DiffLine; path: string; side: "old" | "new" }) {
  if (line.kind === "hunk" || line.kind === "meta") {
    return (
      <li className="diff-line diff-line-meta">
        <span className="diff-line-text">{line.text}</span>
      </li>
    );
  }
  const hidden = side === "old" ? line.kind === "added" : line.kind === "removed";
  const kind = hidden ? "context" : line.kind;
  return (
    <li className={`diff-line diff-line-${kind}`}>
      <LineContent line={line} path={path} />
    </li>
  );
}

export function DiffViewer({
  diff,
  status = "proposed",
  title = "File changes",
  loading = false,
  error = null,
  emptyMessage = "No file changes recorded for this step.",
  defaultMode = "unified",
  collapseThreshold = 14,
  onOpenFile,
  fileDecisions = {},
  onFileDecision,
  decidingFile = null,
}: DiffViewerProps) {
  const [mode, setMode] = useState<"unified" | "side-by-side">(defaultMode);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const files = useMemo(() => parseUnifiedDiff(diff), [diff]);
  const summary = useMemo(() => summarizeDiff(files), [files]);

  if (loading) {
    return <Spinner label="Loading diff…" />;
  }
  if (error) {
    return (
      <Callout tone="danger" title="Could not load the diff">
        {error}
      </Callout>
    );
  }
  if (files.length === 0) {
    return <EmptyState title="No changes" description={emptyMessage} />;
  }

  return (
    <section className="diff-viewer" aria-label={title}>
      <div className="diff-toolbar">
        <div className="flex flex-wrap items-center gap-2">
          <h4 className="text-sm font-semibold">{title}</h4>
          <Badge tone={STATUS_TONE[status]}>{status}</Badge>
          <span className="diff-summary" aria-label={`${summary.files} files, ${summary.additions} additions, ${summary.deletions} deletions`}>
            {summary.files} file{summary.files === 1 ? "" : "s"} · <span className="diff-add">+{summary.additions}</span>{" "}
            <span className="diff-del">−{summary.deletions}</span>
          </span>
        </div>
        <div className="diff-mode-switch" role="group" aria-label="Diff display mode">
          <button
            type="button"
            aria-pressed={mode === "unified"}
            className={mode === "unified" ? "diff-mode active" : "diff-mode"}
            onClick={() => setMode("unified")}
          >
            Unified
          </button>
          <button
            type="button"
            aria-pressed={mode === "side-by-side"}
            className={mode === "side-by-side" ? "diff-mode active" : "diff-mode"}
            onClick={() => setMode("side-by-side")}
          >
            Side by side
          </button>
        </div>
      </div>
      <div className="space-y-3">
        {files.map((file: DiffFile, fileIndex: number) => (
          <article className="diff-file" key={`${file.path}-${fileIndex}`}>
            <div className="diff-file-header">
              <span className="font-mono text-xs">
                {file.path || "(unnamed file)"}
                {file.isNew ? <Badge tone="ok">new</Badge> : null}
                {file.isDeleted ? <Badge tone="danger">deleted</Badge> : null}
              </span>
              <span className="flex flex-wrap items-center gap-1.5">
                {file.path && fileDecisions[file.path] ? (
                  <Badge tone={fileDecisions[file.path] === "accepted" ? "ok" : "danger"}>
                    {fileDecisions[file.path]}
                  </Badge>
                ) : null}
                {onFileDecision && file.path ? (
                  <>
                    <Button
                      size="sm"
                      variant="secondary"
                      aria-label={`Accept ${file.path}`}
                      disabled={decidingFile === file.path}
                      onClick={() => onFileDecision(file.path, "accepted")}
                    >
                      Accept
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      aria-label={`Reject ${file.path}`}
                      disabled={decidingFile === file.path}
                      onClick={() => onFileDecision(file.path, "rejected")}
                    >
                      Reject
                    </Button>
                  </>
                ) : null}
                {onOpenFile && file.path ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    aria-label={`Open ${file.path} in workspace`}
                    onClick={() => onOpenFile(file.path)}
                  >
                    Open file
                  </Button>
                ) : null}
              </span>
            </div>
            {file.hunks.length === 0 ? (
              <p className="p-2 text-xs text-ops-muted">No hunks in this diff.</p>
            ) : (
              file.hunks.map((hunk, hunkIndex) => {
                const key = `${fileIndex}-${hunkIndex}`;
                const isCollapsed =
                  hunk.lines.length > collapseThreshold && collapsed[key] !== false;
                const lines = isCollapsed ? hunk.lines.slice(0, collapseThreshold) : hunk.lines;
                const hiddenCount = hunk.lines.length - collapseThreshold;
                return (
                  <div className="diff-hunk" key={key}>
                    <div className="diff-hunk-header font-mono text-[11px]">{hunk.header}</div>
                    <div
                      className={mode === "side-by-side" ? "diff-grid" : "diff-scroll"}
                      tabIndex={0}
                      role="region"
                      aria-label={`${file.path} ${hunk.header}`}
                    >
                      {mode === "unified" ? (
                        <ol className="diff-lines">
                          {lines.map((line, index) => (
                            <DiffLineRow
                              key={`${index}-${line.kind}`}
                              line={line}
                              path={file.path}
                              side="new"
                            />
                          ))}
                        </ol>
                      ) : (
                        <div className="diff-grid">
                          <ol className="diff-lines" aria-label={`${file.path} before`}>
                            {lines.map((line, index) => (
                              <DiffLineRow
                                key={`old-${index}`}
                                line={line}
                                path={file.path}
                                side="old"
                              />
                            ))}
                          </ol>
                          <ol className="diff-lines" aria-label={`${file.path} after`}>
                            {lines.map((line, index) => (
                              <DiffLineRow
                                key={`new-${index}`}
                                line={line}
                                path={file.path}
                                side="new"
                              />
                            ))}
                          </ol>
                        </div>
                      )}
                    </div>
                    {hunk.lines.length > collapseThreshold ? (
                      <div className="diff-collapse">
                        <Button
                          size="sm"
                          variant="secondary"
                          aria-expanded={!isCollapsed}
                          onClick={() =>
                            setCollapsed((current) => ({ ...current, [key]: !isCollapsed }))
                          }
                        >
                          {isCollapsed ? `Show ${hiddenCount} more lines` : "Collapse hunk"}
                        </Button>
                      </div>
                    ) : null}
                  </div>
                );
              })
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
