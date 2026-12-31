import type { AgentEventRecord, JsonValue } from "@ops/contracts";
import { useEffect, useMemo, useState } from "react";
import { Badge, Button, Card, Callout, EmptyState, Progress, TextInput } from "./ui";

type StreamStatus = "idle" | "connecting" | "live" | "error";

function isRecord(value: JsonValue | undefined): value is Record<string, JsonValue> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function eventTone(kind: string): "accent" | "ok" | "warn" | "danger" | "muted" {
  if (kind.includes("fail") || kind.includes("error") || kind.includes("denied")) {
    return "danger";
  }
  if (kind.includes("approval") || kind.includes("pending")) {
    return "warn";
  }
  if (kind.includes("complete") || kind.includes("finish") || kind.includes("done")) {
    return "ok";
  }
  return "accent";
}

function toolSummary(event: AgentEventRecord): { outputs: string[]; actions: string[] } {
  const data = isRecord(event.data) ? event.data : {};
  const outputs = Array.isArray(data.tool_outputs)
    ? data.tool_outputs.filter((item): item is string => typeof item === "string")
    : [];
  const actions = Array.isArray(data.actions)
    ? data.actions.filter(isRecord).map((action) => {
        const op = typeof action.op === "string" ? action.op : "action";
        const path = typeof action.path === "string" ? action.path : "";
        const ok = action.ok === true;
        return `${op}${path ? ` ${path}` : ""}${action.ok !== undefined ? (ok ? " · ok" : " · failed") : ""}`;
      })
    : [];
  return { outputs, actions };
}

export function SessionStream({ sessionId = "" }: { sessionId?: string } = {}) {
  const initialSessionId = sessionId.trim();
  const [input, setInput] = useState(initialSessionId);
  const [activeSessionId, setActiveSessionId] = useState(initialSessionId);
  const [connectionKey, setConnectionKey] = useState(initialSessionId ? 1 : 0);
  const [events, setEvents] = useState<AgentEventRecord[]>([]);
  const [status, setStatus] = useState<StreamStatus>(
    initialSessionId ? (typeof EventSource === "undefined" ? "error" : "connecting") : "idle",
  );

  useEffect(() => {
    if (!activeSessionId || connectionKey === 0) {
      return;
    }
    if (typeof EventSource === "undefined") {
      return;
    }
    const source = new EventSource(
      `/v1/ops/events?session_id=${encodeURIComponent(activeSessionId)}`,
    );
    source.onopen = () => setStatus("live");
    source.onmessage = (message) => {
      let payload: { type?: string; data?: unknown };
      try {
        payload = JSON.parse(String(message.data)) as { type?: string; data?: unknown };
      } catch {
        return;
      }
      setStatus("live");
      if (payload.type !== "agent_event") {
        return;
      }
      const event = payload.data as AgentEventRecord | undefined;
      if (!event) {
        return;
      }
      setEvents((current) => {
        if (event.id !== undefined && current.some((item) => item.id === event.id)) {
          return current;
        }
        return [...current, event].slice(-500);
      });
    };
    source.onerror = () => setStatus("error");
    return () => source.close();
  }, [activeSessionId, connectionKey]);

  const validate = useMemo(
    () => (item: AgentEventRecord) => item.kind && item.kind.length > 0,
    [],
  );

  const steps = useMemo(() => {
    const values = new Set(
      events
        .map((event) => Number(event.step_index))
        .filter((value) => Number.isFinite(value) && value >= 0),
    );
    return Array.from(values).sort((left, right) => left - right);
  }, [events]);
  const latestStep = steps.length > 0 ? steps[steps.length - 1] : 0;
  const totalSteps = Math.max(1, latestStep + 1);

  const connect = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next = input.trim();
    if (!next) {
      return;
    }
    if (typeof EventSource === "undefined") {
      setStatus("error");
      return;
    }
    setEvents([]);
    setStatus("connecting");
    setActiveSessionId(next);
    setConnectionKey((value) => value + 1);
  };

  return (
    <Card
      title="Live session stream"
      description="Replays persisted agent events and follows new ones over server-sent events (/v1/ops/events?session_id=…)."
    >
      <form className="flex flex-wrap items-end gap-2" onSubmit={connect}>
        <TextInput
          aria-label="Stream session id"
          placeholder="session id"
          value={input}
          onChange={(event) => setInput(event.target.value)}
          className="w-56"
        />
        <Button size="sm" type="submit" variant="secondary" disabled={!input.trim()}>
          Connect stream
        </Button>
        <Badge tone={status === "live" ? "ok" : status === "error" ? "danger" : "muted"}>
          {status}
        </Badge>
      </form>

      {status === "error" ? (
        <div className="mt-3">
          <Callout tone="warn" title="Stream interrupted">
            The event stream dropped. Reconnect to replay anything that was missed.
          </Callout>
        </div>
      ) : null}

      {connectionKey > 0 ? (
        <div className="mt-4">
          <Progress
            value={Math.min(latestStep + 1, totalSteps)}
            max={totalSteps}
            label="Session step progress"
            tone="accent"
          />
          <p className="mt-1 text-xs text-ops-muted">
            {events.length} event(s) · {steps.length} step(s) observed · latest step {latestStep}
          </p>
        </div>
      ) : null}

      {connectionKey > 0 && events.length === 0 ? (
        <div className="mt-4">
          <EmptyState
            title="No events yet"
            description="Events will appear here as the session runs."
          />
        </div>
      ) : (
        <ol className="mt-4 space-y-2" aria-label="Live session events">
          {events.filter(validate).map((event, index) => {
            const { outputs, actions } = toolSummary(event);
            const hasTools = outputs.length > 0 || actions.length > 0;
            return (
              <li
                key={event.id ?? `${event.kind}-${event.step_index}-${index}`}
                className="rounded-ops border border-ops-border p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex flex-wrap items-center gap-2">
                    <Badge tone={eventTone(event.kind)}>{event.kind}</Badge>
                    <span className="text-xs text-ops-muted">
                      step {event.step_index} · {event.agent}
                    </span>
                  </span>
                  {event.created_at ? (
                    <span className="text-xs text-ops-muted">{event.created_at}</span>
                  ) : null}
                </div>
                <p className="mt-1 text-sm">{event.message}</p>
                {hasTools ? (
                  <div className="mt-2 space-y-1" aria-label={`Tool calls for ${event.kind}`}>
                    {actions.length > 0 ? (
                      <ul className="space-y-1 text-xs">
                        {actions.map((action, actionIndex) => (
                          <li
                            key={`${action}-${actionIndex}`}
                            className="rounded-ops border border-ops-border bg-ops-alt px-2 py-1 font-mono"
                          >
                            {action}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                    {outputs.length > 0 ? (
                      <ul className="space-y-1 text-xs">
                        {outputs.map((output, outputIndex) => (
                          <li
                            key={`${output}-${outputIndex}`}
                            className="rounded-ops border border-ops-border bg-ops-alt px-2 py-1 font-mono"
                          >
                            {output}
                          </li>
                        ))}
                      </ul>
                    ) : null}
                  </div>
                ) : null}
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}
