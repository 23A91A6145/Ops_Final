import { useMutation, useQuery } from "@tanstack/react-query";
import type { ResearchResponse } from "@ops/contracts";
import { timeAgo } from "@ops/shared";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Badge,
  Button,
  Callout,
  Card,
  EmptyState,
  PageHeader,
  Spinner,
  Stat,
  TextArea,
  TextInput,
} from "../components/ui";
import { api, ensureCsrf, queryKeys, hasWorkspaceAccess} from "../lib/api";
import { useToast } from "../lib/toast-context";

function safeHttpUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
  } catch {
    return null;
  }
}

export function ResearchPage() {
  const { notify } = useToast();
  const [query, setQuery] = useState("");
  const [url, setUrl] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [result, setResult] = useState<ResearchResponse | null>(null);

  const auth = useQuery({ queryKey: queryKeys.auth, queryFn: () => api.authStatus() });
  const signedIn = hasWorkspaceAccess(auth.data);
  const sources = useQuery({
    queryKey: queryKeys.hubSources,
    queryFn: () => api.hubSources({ limit: 25, offset: 0 }),
    enabled: signedIn,
  });
  const stale = useQuery({
    queryKey: queryKeys.hubStale,
    queryFn: () => api.hubStale({ limit: 10, offset: 0 }),
    enabled: signedIn,
  });

  const research = useMutation({
    mutationFn: async () => {
      await ensureCsrf();
      return api.research({ query: query.trim(), url: url.trim() });
    },
    onSuccess: (data) => {
      setResult(data);
      setFormError(null);
      notify(
        data.cached
          ? "Research result served from the local cache."
          : "Documentation fetched and sanitized.",
        { tone: "ok" },
      );
    },
    onError: (error: unknown) => {
      const message = error instanceof Error ? error.message : "Research request failed.";
      setFormError(message);
      notify(message, { tone: "danger" });
    },
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!query.trim() || !url.trim()) {
      setFormError("Enter both a query and an allow-listed documentation URL.");
      return;
    }
    let parsed: URL;
    try {
      parsed = new URL(url.trim());
    } catch {
      setFormError("URL must be a valid absolute http(s) documentation URL.");
      return;
    }
    if (!["http:", "https:"].includes(parsed.protocol)) {
      setFormError("Only http and https documentation URLs are allowed.");
      return;
    }
    setFormError(null);
    research.mutate();
  };

  const snippets = result?.snippets ?? [];
  const blocked = result?.blocked ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="AI Intelligence"
        title="Research"
        description="Read public technical documentation with an allow-list, robots checks, local caching, and prompt-injection stripping. Research never sends chat completions or uploads prompts."
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Card
            title="Fetch documentation"
            description="Provide a focused query and a documentation URL. Arbitrary hosts are rejected by the backend allow-list."
          >
            <form className="space-y-3" onSubmit={submit}>
              <TextArea
                label="Query"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="What does the provider rate-limit guidance say about reset windows?"
                maxLength={500}
                required
                disabled={research.isPending}
              />
              <TextInput
                label="Documentation URL"
                type="url"
                value={url}
                onChange={(event) => setUrl(event.target.value)}
                placeholder="https://docs.example.com/limits"
                hint="Only allow-listed public documentation origins are fetched."
                required
                disabled={research.isPending}
              />
              {formError ? <p className="text-xs text-ops-danger">{formError}</p> : null}
              <div className="flex flex-wrap items-center gap-3">
                <Button type="submit" variant="primary" disabled={research.isPending}>
                  {research.isPending ? "Fetching…" : "Run research"}
                </Button>
                <span className="text-xs text-ops-muted">
                  Local cache · robots respected · injection stripped
                </span>
              </div>
            </form>
          </Card>

          <Callout tone="accent" title="Safety boundary">
            <ul className="list-disc space-y-1 pl-4">
              <li>Only allow-listed documentation hosts are fetched over http(s).</li>
              <li>robots.txt is checked before retrieval; blocked URLs are reported, not fetched.</li>
              <li>Instruction-like lines are stripped before snippets are returned.</li>
              <li>No chat completion, paid API call, or upload happens during research.</li>
            </ul>
          </Callout>
        </div>

        <div className="space-y-4">
          {result ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Snippets" value={snippets.length} hint={result.cached ? "from cache" : "fresh fetch"} />
              <Stat label="Blocked URLs" value={blocked.length} hint="robots or allow-list" />
              <Stat label="Lines removed" value={result.removed_lines} hint="injection patterns stripped" />
              <Stat label="Cached" value={result.cached ? "yes" : "no"} hint="local cache policy" />
            </div>
          ) : null}

          <Card
            title="Result"
            description="Sanitized snippets and summary returned by /v1/ops/research."
            actions={result ? <Badge tone="ok">sanitized</Badge> : <Badge>idle</Badge>}
          >
            {!result ? (
              <EmptyState
                title="No research results yet"
                description="Submit a query and documentation URL to see fetched, sanitized snippets here."
              />
            ) : (
              <div className="space-y-4">
                {result.summary ? (
                  <div className="rounded-ops border border-ops-border bg-ops-alt/70 p-3">
                    <p className="ops-eyebrow mb-1">Summary</p>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed">{result.summary}</p>
                  </div>
                ) : null}

                {blocked.length > 0 ? (
                  <Callout tone="warn" title="Blocked URLs">
                    <ul className="list-disc space-y-1 pl-4 font-mono text-xs">
                      {blocked.map((item) => (
                        <li key={item} className="break-all">
                          {item}
                        </li>
                      ))}
                    </ul>
                  </Callout>
                ) : null}

                {snippets.length === 0 ? (
                  <EmptyState
                    title="No snippets returned"
                    description="The URL may be blocked, unreachable, or contain no text matching the query."
                  />
                ) : (
                  <ul className="space-y-3">
                    {snippets.map((snippet, index) => (
                      <li
                        key={`${snippet.url}-${snippet.fetched_at}-${index}`}
                        className="rounded-ops border border-ops-border bg-ops-alt/60 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-ops-muted">
                          <a
                            className="break-all font-mono text-ops-accent hover:underline"
                            href={snippet.url}
                            target="_blank"
                            rel="noreferrer noopener"
                          >
                            {snippet.url}
                          </a>
                          <span>fetched {timeAgo(snippet.fetched_at)}</span>
                        </div>
                        <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ops border border-ops-border bg-ops-bg p-3 font-mono text-xs leading-relaxed">
                          {snippet.text}
                        </pre>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}
          </Card>

          <Card title="Next step" description="Take verified research notes into planning or a workflow.">
            <div className="flex flex-wrap gap-2">
              <Link
                className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
                to="/planner"
              >
                Open Planner
              </Link>
              <Link
                className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
                to="/workflows"
              >
                Open SDLC Workflows
              </Link>
              <Link
                className="ops-control inline-flex h-8 items-center rounded-ops border border-ops-border bg-ops-alt px-3 text-xs hover:border-ops-accent"
                to="/memory"
              >
                Save to project memory
              </Link>
            </div>
          </Card>

          <Card
            title="Configured Data Hub sources"
            description="Shared read-only catalog sources (global scope, not workspace-isolated). Fixture-seeded records are not live-verified."
            actions={<Badge>global catalog</Badge>}
          >
            {!signedIn ? (
              <EmptyState
                title="Sign in to view sources"
                description="Sign in to inspect Data Hub sources, trust levels, and freshness warnings."
              />
            ) : sources.isLoading ? (
              <Spinner label="Loading Data Hub sources…" />
            ) : sources.isError ? (
              <Callout tone="danger" title="Sources unavailable">
                Could not load Data Hub sources from the gateway.
              </Callout>
            ) : (
              <div className="space-y-3">
                {stale.data && stale.data.total > 0 ? (
                  <Callout tone="warn" title={`${stale.data.total} stale Data Hub item${stale.data.total === 1 ? "" : "s"}`}>
                    Some imported catalog records exceed their freshness threshold (as of {stale.data.as_of}). Treat them as stale until re-verified.
                  </Callout>
                ) : null}
                {(sources.data?.items ?? []).length === 0 ? (
                  <EmptyState
                    title="No Data Hub sources registered"
                    description="Seed or run the offline Data Hub collector (ops hub) to populate source provenance."
                  />
                ) : (
                  <ul className="space-y-2" aria-label="Configured Data Hub sources">
                    {(sources.data?.items ?? []).map((source) => {
                      const href = safeHttpUrl(source.url);
                      return (
                        <li
                          key={source.source_id}
                          className="rounded-ops border border-ops-border bg-ops-alt/60 p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-medium">{source.title}</span>
                            <div className="flex flex-wrap gap-1">
                              <Badge tone="accent">{source.trust_level}</Badge>
                              <Badge tone={source.confidence === "high" ? "ok" : "warn"}>
                                {source.confidence} confidence
                              </Badge>
                            </div>
                          </div>
                          <p className="mt-1 text-ops-muted">
                            <span className="font-mono">{source.source_id}</span> · {source.source_type} · fetched{" "}
                            {timeAgo(source.fetched_at)}
                            {source.verified_on ? ` · verified ${source.verified_on}` : " · unverified date"}
                          </p>
                          {href ? (
                            <a
                              className="mt-1 inline-block break-all font-mono text-[11px] text-ops-accent hover:underline"
                              href={href}
                              target="_blank"
                              rel="noreferrer noopener"
                            >
                              {href}
                            </a>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
