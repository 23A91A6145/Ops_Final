import {
  useId,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

const buttonVariants: Record<ButtonVariant, string> = {
  primary:
    "bg-ops-accent text-ops-accent-text shadow-[0_8px_20px_-14px_var(--ops-accent)] hover:opacity-90",
  secondary: "border border-ops-border bg-ops-alt text-ops-text hover:border-ops-accent",
  ghost: "text-ops-muted hover:bg-ops-alt hover:text-ops-text",
  danger: "border border-ops-danger/60 text-ops-danger hover:bg-ops-danger/10",
};

const buttonSizes: Record<ButtonSize, string> = {
  sm: "h-8 px-2.5 text-xs",
  md: "h-9 px-3.5 text-sm",
};

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  type = "button",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-2 rounded-ops font-medium transition-[background-color,border-color,color,opacity,box-shadow,transform] duration-150 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100 ${buttonVariants[variant]} ${buttonSizes[size]} ${className}`}
      {...props}
    />
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded border border-ops-border bg-ops-surface px-1.5 py-0.5 font-mono text-[11px] text-ops-muted shadow-[inset_0_-1px_0_var(--ops-border)]">
      {children}
    </kbd>
  );
}

export function Badge({
  tone = "muted",
  children,
}: {
  tone?: "muted" | "ok" | "warn" | "danger" | "accent";
  children: ReactNode;
}) {
  const palette: Record<string, string> = {
    muted: "border-ops-border bg-ops-alt/60 text-ops-muted",
    ok: "border-ops-ok/40 bg-ops-ok/5 text-ops-ok",
    warn: "border-ops-warn/40 bg-ops-warn/5 text-ops-warn",
    danger: "border-ops-danger/40 bg-ops-danger/5 text-ops-danger",
    accent: "border-ops-accent/50 bg-ops-accent/5 text-ops-accent",
  };
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium leading-4 ${palette[tone]}`}
    >
      {children}
    </span>
  );
}

export function Card({
  title,
  description,
  actions,
  children,
  className = "",
  bodyClassName = "",
}: {
  title?: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <section className={`ops-card ${className}`}>
      {title || actions ? (
        <div className="flex flex-wrap items-start justify-between gap-2 border-b border-ops-border px-4 py-3">
          <div className="min-w-0">
            {title ? <h2 className="text-sm font-semibold tracking-tight">{title}</h2> : null}
            {description ? (
              <p className="mt-1 max-w-2xl text-xs leading-relaxed text-ops-muted">{description}</p>
            ) : null}
          </div>
          {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
        </div>
      ) : null}
      <div className={`p-4 ${bodyClassName}`}>{children}</div>
    </section>
  );
}

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  eyebrow?: string;
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        {eyebrow ? <p className="ops-eyebrow mb-1.5">{eyebrow}</p> : null}
        <h1 className="truncate text-[1.7rem] font-semibold leading-tight tracking-tight sm:text-[1.85rem]">
          {title}
        </h1>
        {description ? (
          <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-ops-muted">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tone?: "default" | "accent" | "ok" | "warn" | "danger";
}) {
  const accent: Record<string, string> = {
    default: "",
    accent: "border-ops-accent/35",
    ok: "border-ops-ok/30",
    warn: "border-ops-warn/35",
    danger: "border-ops-danger/35",
  };
  return (
    <div
      className={`ops-stat rounded-ops border border-ops-border bg-ops-alt/80 p-3.5 ${accent[tone]}`}
    >
      <p className="text-[11px] font-medium uppercase tracking-wider text-ops-muted">{label}</p>
      <p className="mt-1.5 break-words text-base font-semibold leading-snug tracking-tight sm:text-lg">
        {value}
      </p>
      {hint ? <p className="mt-1 break-words text-xs leading-relaxed text-ops-muted">{hint}</p> : null}
    </div>
  );
}

export function Field({
  label,
  hint,
  error,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  htmlFor: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1">
      <label htmlFor={htmlFor} className="block text-xs font-medium text-ops-muted">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} className="text-xs text-ops-danger">
          {error}
        </p>
      ) : hint ? (
        <p id={`${htmlFor}-hint`} className="text-xs text-ops-muted">
          {hint}
        </p>
      ) : null}
    </div>
  );
}

const inputClass =
  "ops-control w-full rounded-ops border border-ops-border bg-ops-alt px-3 py-2 text-sm text-ops-text placeholder:text-ops-muted focus:border-ops-accent disabled:opacity-60";

export function TextInput({
  label,
  hint,
  error,
  id,
  className = "",
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label?: string; hint?: string; error?: string }) {
  const generated = useId();
  const fieldId = id ?? generated;
  const describedBy = error
    ? `${fieldId}-error`
    : hint
      ? `${fieldId}-hint`
      : undefined;
  const input = (
    <input
      id={fieldId}
      className={`${inputClass} ${className}`}
      {...props}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
    />
  );
  if (!label) {
    return input;
  }
  return (
    <Field label={label} hint={hint} error={error} htmlFor={fieldId}>
      {input}
    </Field>
  );
}

export function TextArea({
  label,
  hint,
  error,
  id,
  className = "",
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & {
  label?: string;
  hint?: string;
  error?: string;
}) {
  const generated = useId();
  const fieldId = id ?? generated;
  const describedBy = error
    ? `${fieldId}-error`
    : hint
      ? `${fieldId}-hint`
      : undefined;
  const control = (
    <textarea
      id={fieldId}
      className={`${inputClass} min-h-24 ${className}`}
      {...props}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
    />
  );
  if (!label) {
    return control;
  }
  return (
    <Field label={label} hint={hint} error={error} htmlFor={fieldId}>
      {control}
    </Field>
  );
}

export function Select({
  label,
  hint,
  error,
  id,
  className = "",
  children,
  ...props
}: SelectHTMLAttributes<HTMLSelectElement> & {
  label?: string;
  hint?: string;
  error?: string;
}) {
  const generated = useId();
  const fieldId = id ?? generated;
  const describedBy = error
    ? `${fieldId}-error`
    : hint
      ? `${fieldId}-hint`
      : undefined;
  const control = (
    <select
      id={fieldId}
      className={`ops-select ${inputClass} ${className}`}
      {...props}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
    >
      {children}
    </select>
  );
  if (!label) {
    return control;
  }
  return (
    <Field label={label} hint={hint} error={error} htmlFor={fieldId}>
      {control}
    </Field>
  );
}

export function Checkbox({
  label,
  hint,
  id,
  className = "",
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
  label: ReactNode;
  hint?: string;
}) {
  const generated = useId();
  const fieldId = id ?? generated;
  const hintId = hint ? `${fieldId}-hint` : undefined;
  return (
    <label htmlFor={fieldId} className={`ops-checkbox-label flex cursor-pointer items-start gap-2.5 text-sm ${className}`}>
      <input
        id={fieldId}
        type="checkbox"
        className="ops-checkbox mt-0.5 shrink-0"
        aria-describedby={hintId}
        {...props}
      />
      <span className="min-w-0">
        <span className="block leading-5">{label}</span>
        {hint ? (
          <span id={hintId} className="mt-0.5 block text-xs leading-4 text-ops-muted">
            {hint}
          </span>
        ) : null}
      </span>
    </label>
  );
}

export interface TabItem {
  id: string;
  label: string;
}

export function Tabs({
  items,
  value,
  onChange,
  label,
  idPrefix = "tabs",
}: {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  label: string;
  idPrefix?: string;
}) {
  const moveFocus = (event: ReactKeyboardEvent<HTMLButtonElement>, index: number) => {
    const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
    if (!keys.includes(event.key)) {
      return;
    }
    event.preventDefault();
    let nextIndex = index;
    if (event.key === "ArrowRight") {
      nextIndex = (index + 1) % items.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (index - 1 + items.length) % items.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = items.length - 1;
    }
    const nextItem = items[nextIndex];
    if (!nextItem) {
      return;
    }
    onChange(nextItem.id);
    const tabs = event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>(
      '[role="tab"]',
    );
    tabs?.[nextIndex]?.focus();
  };

  return (
    <div role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-ops-border">
      {items.map((item, index) => {
        const selected = item.id === value;
        return (
          <button
            key={item.id}
            id={`${idPrefix}-tab-${item.id}`}
            role="tab"
            type="button"
            aria-selected={selected}
            aria-controls={`${idPrefix}-panel-${item.id}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(item.id)}
            onKeyDown={(event) => moveFocus(event, index)}
            className={`rounded-t-ops px-3 py-2 text-sm ${
              selected
                ? "border-b-2 border-ops-accent text-ops-text"
                : "text-ops-muted hover:text-ops-text"
            }`}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-ops-muted">
      <span
        aria-hidden="true"
        className="h-4 w-4 animate-spin rounded-full border-2 border-ops-border border-t-ops-accent"
      />
      {label}
    </span>
  );
}

export function Progress({
  value,
  max = 100,
  label,
  tone,
}: {
  value: number;
  max?: number;
  label: string;
  tone?: "ok" | "warn" | "danger" | "accent";
}) {
  const ratio = max > 0 ? Math.max(0, Math.min(1, value / max)) : 0;
  const resolvedTone = tone ?? (ratio >= 0.85 ? "danger" : ratio >= 0.6 ? "warn" : "ok");
  const fill: Record<string, string> = {
    ok: "bg-ops-ok",
    warn: "bg-ops-warn",
    danger: "bg-ops-danger",
    accent: "bg-ops-accent",
  };
  return (
    <div
      className="h-2 overflow-hidden rounded-full bg-ops-border/70"
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(ratio * 100)}
    >
      <div
        className={`h-full rounded-full transition-[width] duration-300 ${fill[resolvedTone]}`}
        style={{ width: `${Math.round(ratio * 100)}%` }}
      />
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-ops border border-dashed border-ops-border p-6 text-center">
      <p className="font-medium">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-ops-muted">{description}</p>
      {action ? <div className="mt-3 flex justify-center">{action}</div> : null}
    </div>
  );
}

export function Callout({
  tone = "accent",
  title,
  children,
}: {
  tone?: "accent" | "warn" | "danger";
  title?: string;
  children: ReactNode;
}) {
  const palette: Record<string, string> = {
    accent: "border-ops-accent/40 bg-ops-accent/5",
    warn: "border-ops-warn/40 bg-ops-warn/5",
    danger: "border-ops-danger/40 bg-ops-danger/5",
  };
  return (
    <div className={`rounded-ops border p-3 text-sm ${palette[tone]}`}>
      {title ? <p className="mb-1 font-medium">{title}</p> : null}
      <div className="text-ops-muted">{children}</div>
    </div>
  );
}
