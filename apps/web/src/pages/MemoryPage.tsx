import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  MemoryIndexSearchResponse,
  MemorySearchHit,
  ProjectMemoryEntry,
} from "@ops/contracts";
import { timeAgo } from "@ops/shared";
import { useState, type FormEvent } from "react";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Select,
  Spinner,
  Stat,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys } from "../lib/api";
import { useToast } from "../lib/toast-context";

const KINDS = ["note", "fact", "preference", "decision", "procedure"];
const SOURCES = ["user", "repo", "upload", "tool_output", "automation", "untrusted"];
const selectClass =
  "ops-select ops-control w-full rounded-ops border border-ops-border bg-ops-alt px-3 py-2 pr-9 text-sm text-ops-text";

function trustBadge(entry: ProjectMemoryEntry) {
  return entry.trusted ? (
    <Badge tone="ok">trusted · user</Badge>
  ) : (
    <Badge tone="warn">untrusted · evidence only</Badge>
  );
}

function SearchHitRow({ hit }: { hit: MemorySearchHit }) {
  return (
    <li className="rounded-ops border border-ops-border bg-ops-alt p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="truncate font-mono text-xs">{hit.path}</span>
        <Badge>{hit.source}</Badge>
      </div>
      <p className="mt-1 text-xs text-ops-muted">
        {hit.title || "chunk"} · lines {hit.start_line}–{hit.end_line}
      </p>
      <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px]">
        {hit.text}
      </pre>
    </li>
  );
}

export function MemoryPage() {
  const { notify } = useToast();
  const queryClient = useQueryClient();
  const [rootInput, setRootInput] = useState(".");
  const [root, setRoot] = useState(".");
  const [content, setContent] = useState("");
  const [kind, setKind] = useState("note");
  const [source, setSource] = useState("user");
  const [tags, setTags] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [embeddingProvider, setEmbeddingProvider] = useState("");
  const [searchResult, setSearchResult] = useState<MemoryIndexSearchResponse | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  const entries = useQuery({
    queryKey: queryKeys.memory(root),
    queryFn: () => api.memoryEntries(root),
  });
  const sessions = useQuery({
    queryKey: queryKeys.memorySessions,
    queryFn: () => api.memorySessions(),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["memory"] });
  };

  const addEntry = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.createMemoryEntry({
        root,
        content,
        kind,
        source,
        tags: tags
          .split(/[,\s]+/)
          .map((tag) => tag.trim())
          .filter(Boolean),
      });
    },
    onSuccess: (result) => {
      setContent("");
      setTags("");
      refresh();
      notify(
        result.entry.trusted
          ? "Trusted memory entry saved for this project."
          : "Untrusted memory saved as evidence only — never policy.",
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not save memory.", {
        tone: "danger",
      });
    },
  });

  const deleteEntry = useMutation({
    mutationFn: async (entryId: string) => {
      await ensureCsrf();
      return api.deleteMemoryEntry(entryId, root);
    },
    onSuccess: () => {
      refresh();
      notify("Memory entry deleted.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not delete memory.", {
        tone: "danger",
      });
    },
  });

  const buildIndex = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.buildMemoryIndex({
        root,
        force: true,
        ...(embeddingProvider ? { provider: embeddingProvider } : {}),
      });
    },
    onSuccess: (result) => {
      refresh();
      const embedded = result.embeddings;
      notify(
        embedded
          ? `Indexed ${result.report.files_indexed} files and stored ${embedded.stored} ${embedded.provider}/${embedded.model} embeddings.`
          : `Indexed ${result.report.files_indexed} files (${result.report.files_skipped} skipped by ignore rules).`,
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Index build failed.", { tone: "danger" });
    },
  });

  const clearMemory = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.clearMemory({ root, include_index: true });
    },
    onSuccess: (result) => {
      setConfirmClear(false);
      setSearchResult(null);
      refresh();
      notify(
        `Deleted ${result.deleted_entries} entries and ${result.index_cleared.files} indexed files.`,
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not clear memory.", {
        tone: "danger",
      });
    },
  });

  const searchIndex = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.searchMemoryIndex({
        root,
        query: searchQuery,
        top_k: 8,
        ...(embeddingProvider ? { provider: embeddingProvider } : {}),
      });
    },
    onSuccess: (result) => setSearchResult(result),
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Index search failed.", { tone: "danger" });
    },
  });

  const deleteSession = useMutation({
    mutationFn: async (sessionId: string) => {
      await ensureCsrf();
      return api.deleteMemorySession(sessionId);
    },
    onSuccess: () => {
      refresh();
      notify("Session memory deleted.", { tone: "ok" });
    },
    onError: (error: unknown) => {
      notify(error instanceof Error ? error.message : "Could not delete session memory.", {
        tone: "danger",
      });
    },
  });

  const data = entries.data;
  const memoryEntries = data?.entries ?? [];
  const index = data?.index;
  const sessionRows = sessions.data?.sessions ?? [];

  const applyRoot = (event: FormEvent) => {
    event.preventDefault();
    const next = rootInput.trim() || ".";
    setRoot(next);
    setSearchResult(null);
    setConfirmClear(false);
  };

  const submitEntry = (event: FormEvent) => {
    event.preventDefault();
    if (!content.trim()) {
      notify("Write something to remember first.", { tone: "warn" });
      return;
    }
    addEntry.mutate();
  };

  const submitSearch = (event: FormEvent) => {
    event.preventDefault();
    if (!searchQuery.trim()) {
      notify("Enter a search query.", { tone: "warn" });
      return;
    }
    searchIndex.mutate();
  };

  return (
    <div>
      <PageHeader
        title="Memory"
        description="Inspect and delete per-user, per-project memory. Untrusted text stays labelled evidence and never becomes policy."
        actions={
          <>
            <Button size="sm" onClick={() => refresh()}>
              Refresh
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={buildIndex.isPending}
              onClick={() => buildIndex.mutate()}
            >
              Build scoped index
            </Button>
          </>
        }
      />

      <Card className="mb-4" title="Project scope" description="Memory is isolated by workspace, user, and absolute project root.">
        <form className="flex flex-wrap items-end gap-2" onSubmit={applyRoot}>
          <div className="min-w-[14rem] flex-1">
            <TextInput
              label="Project root"
              value={rootInput}
              onChange={(event) => setRootInput(event.target.value)}
              placeholder="."
            />
          </div>
          <Button type="submit">Load memory</Button>
        </form>
        {data?.scope ? (
          <p className="mt-3 break-all font-mono text-xs text-ops-muted">
            {data.scope.workspace_id} · {data.scope.user_id} · {data.scope.project_root}
          </p>
        ) : null}
      </Card>

      {entries.isLoading ? (
        <Spinner label="Loading memory" />
      ) : entries.isError ? (
        <Callout tone="danger" title="Memory unavailable">
          {entries.error instanceof Error
            ? entries.error.message
            : "Could not load memory. Sign in to the local Studio and retry."}
        </Callout>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <Stat
              label="Project entries"
              value={memoryEntries.length}
              hint={`${data?.stats.trusted ?? 0} trusted · ${data?.stats.untrusted ?? 0} untrusted`}
            />
            <Stat
              label="Retention"
              value={data?.retention.max_items ?? 50}
              hint="newest entries kept per user/project"
            />
            <Stat
              label="Indexed files"
              value={index?.files ?? 0}
              hint={`${index?.chunks ?? 0} chunks · ${index?.ignore_files.length ?? 0} ignore files`}
            />
            <Stat
              label="Embeddings"
              value={index?.embeddings ?? 0}
              hint={
                index?.embeddings
                  ? index.embedding_model
                  : index?.use_embeddings
                    ? index.embedding_model
                    : "disabled (opt-in)"
              }
            />
          </div>

          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Card
              title="Add memory"
              description="User notes are trusted context; imported and tool text is untrusted evidence."
            >
              <form className="space-y-3" onSubmit={submitEntry} data-testid="memory-add-form">
                <TextArea
                  label="Content"
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  placeholder="Stable fact, decision, or preference for this project"
                  data-testid="memory-content"
                />
                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block space-y-1">
                    <span className="block text-xs font-medium text-ops-muted">Kind</span>
                    <select
                      className={selectClass}
                      value={kind}
                      onChange={(event) => setKind(event.target.value)}
                    >
                      {KINDS.map((item) => (
                        <option key={item} value={item}>
                          {item}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block space-y-1">
                    <span className="block text-xs font-medium text-ops-muted">Source</span>
                    <select
                      className={selectClass}
                      value={source}
                      onChange={(event) => setSource(event.target.value)}
                    >
                      {SOURCES.map((item) => (
                        <option key={item} value={item}>
                          {item === "user" ? "user · trusted" : `${item} · untrusted`}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <TextInput
                  label="Tags"
                  value={tags}
                  onChange={(event) => setTags(event.target.value)}
                  placeholder="tests, architecture"
                />
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" variant="primary" disabled={addEntry.isPending} data-testid="memory-add-submit">
                    Save memory
                  </Button>
                  {confirmClear ? (
                    <>
                      <Button
                        variant="danger"
                        disabled={clearMemory.isPending}
                        onClick={() => clearMemory.mutate()}
                      >
                        Confirm clear project memory + index
                      </Button>
                      <Button variant="ghost" onClick={() => setConfirmClear(false)}>
                        Cancel
                      </Button>
                    </>
                  ) : (
                    <Button variant="danger" onClick={() => setConfirmClear(true)}>
                      Clear memory + index
                    </Button>
                  )}
                </div>
                <p className="text-xs text-ops-muted">{data?.policy}</p>
              </form>
            </Card>

            <Card
              title="Index search"
              description="Scoped FTS5 search. Ignored paths and secret files never enter the index."
            >
              <div className="mb-3 max-w-sm">
                <Select
                  label="Embedding provider (optional)"
                  value={embeddingProvider}
                  onChange={(event) => setEmbeddingProvider(event.target.value)}
                  hint={
                    (index?.embedding_providers ?? []).length
                      ? "Build the index with this provider to store vectors, then search."
                      : "No enabled provider declares embeddings support; FTS-only search is used."
                  }
                  data-testid="memory-embedding-provider"
                >
                  <option value="">Local FTS only</option>
                  {(index?.embedding_providers ?? []).map((name) => (
                    <option key={name} value={name}>
                      {name}
                    </option>
                  ))}
                </Select>
              </div>
              <form className="flex flex-wrap items-end gap-2" onSubmit={submitSearch}>
                <div className="min-w-[12rem] flex-1">
                  <TextInput
                    label="Search indexed files"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="retry upload"
                  />
                </div>
                <Button type="submit" disabled={searchIndex.isPending}>
                  Search
                </Button>
              </form>
              <div className="mt-3">
                {searchResult ? (
                  <>
                    {searchResult.semantic ? (
                      <p className="mb-2 text-xs text-ops-muted">
                        <Badge tone="accent">hybrid</Badge> Query embedded with{" "}
                        {searchResult.semantic.provider}/{searchResult.semantic.model} (
                        {searchResult.semantic.dimensions} dimensions).
                      </p>
                    ) : null}
                    {searchResult.hits.length ? (
                      <ul className="space-y-2" aria-label="Index search results">
                        {searchResult.hits.map((hit) => (
                          <SearchHitRow key={hit.chunk_id} hit={hit} />
                        ))}
                      </ul>
                    ) : (
                      <EmptyState
                        title="No matching chunks"
                        description="Build the index after editing files, then search again."
                      />
                    )}
                  </>
                ) : (
                  <p className="text-xs text-ops-muted">
                    Embedding model: {index?.embedding_model ?? "disabled"}. Embeddings are
                    deterministic and opt-in; provider vectors are only created when a provider is
                    selected.
                  </p>
                )}
              </div>
            </Card>
          </div>

          <Card
            className="mt-4"
            title="Project memory entries"
            description="Only your entries for this workspace and project are shown."
          >
            {memoryEntries.length === 0 ? (
              <EmptyState
                title="No project memory yet"
                description="Add a note above, or ingest untrusted evidence with an explicit source label."
              />
            ) : (
              <ul className="space-y-2" aria-label="Project memory entries">
                {memoryEntries.map((entry) => (
                  <li
                    key={entry.entry_id}
                    className="rounded-ops border border-ops-border bg-ops-alt p-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone="accent">{entry.kind}</Badge>
                        <Badge>{entry.source}</Badge>
                        {trustBadge(entry)}
                        {entry.tags.map((tag) => (
                          <Badge key={tag}>#{tag}</Badge>
                        ))}
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs text-ops-muted">
                          {entry.created_at ? timeAgo(entry.created_at) : "just now"}
                        </span>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={deleteEntry.isPending}
                          onClick={() => deleteEntry.mutate(entry.entry_id)}
                        >
                          Delete
                        </Button>
                      </div>
                    </div>
                    <p className="mt-2 whitespace-pre-wrap break-words text-sm">{entry.content}</p>
                    <p className="mt-1 font-mono text-[11px] text-ops-muted">{entry.entry_id}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card
            className="mt-4"
            title="Session memory files"
            description="Per-session PLAN.md, MEMORY.md, DECISIONS.md, and QUOTA.md are inspected and deleted in the current workspace."
          >
            {sessions.isError ? (
              <Callout tone="warn" title="Session memory unavailable">
                {sessions.error instanceof Error
                  ? sessions.error.message
                  : "Could not load session memory."}
              </Callout>
            ) : sessionRows.length === 0 ? (
              <EmptyState
                title="No session memory"
                description="Session snapshots appear after agent runs write memory files."
              />
            ) : (
              <div className="space-y-3">
                {sessionRows.map((session) => (
                  <details
                    key={session.session_id}
                    className="rounded-ops border border-ops-border bg-ops-alt p-3"
                  >
                    <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs">{session.session_id}</span>
                      <span className="flex items-center gap-2">
                        <Badge>{Object.keys(session.files).length} files</Badge>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={deleteSession.isPending}
                          onClick={(event) => {
                            event.preventDefault();
                            deleteSession.mutate(session.session_id);
                          }}
                        >
                          Delete session memory
                        </Button>
                      </span>
                    </summary>
                    <div className="mt-3 space-y-2">
                      {Object.entries(session.files).map(([name, text]) => (
                        <div key={name}>
                          <p className="text-xs font-semibold">{name}</p>
                          <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-2 font-mono text-[11px]">
                            {text}
                          </pre>
                        </div>
                      ))}
                    </div>
                  </details>
                ))}
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
