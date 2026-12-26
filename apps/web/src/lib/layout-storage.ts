export const RAIL_DEFAULT = 248;
export const RAIL_MIN = 200;
export const RAIL_MAX = 360;

export const EDITOR_DEFAULT = 440;
export const EDITOR_MIN = 240;
export const EDITOR_MAX = 720;

export function clampRail(value: number): number {
  return Math.min(RAIL_MAX, Math.max(RAIL_MIN, Math.round(value)));
}

export function clampEditorHeight(value: number): number {
  return Math.min(EDITOR_MAX, Math.max(EDITOR_MIN, Math.round(value)));
}

function readNumber(key: string): number | null {
  if (typeof localStorage === "undefined") {
    return null;
  }
  const raw = localStorage.getItem(key);
  if (!raw) {
    return null;
  }
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) ? parsed : null;
}

function writeNumber(key: string, value: number): void {
  if (typeof localStorage === "undefined") {
    return;
  }
  localStorage.setItem(key, String(value));
}

export function readRailWidth(): number {
  return clampRail(readNumber("ops.layout.rail") ?? RAIL_DEFAULT);
}

export function persistRailWidth(value: number): void {
  writeNumber("ops.layout.rail", clampRail(value));
}

export function readRailCollapsed(): boolean {
  if (typeof localStorage === "undefined") {
    return false;
  }
  return localStorage.getItem("ops.layout.rail.collapsed") === "true";
}

export function persistRailCollapsed(value: boolean): void {
  if (typeof localStorage === "undefined") {
    return;
  }
  localStorage.setItem("ops.layout.rail.collapsed", String(value));
}

export function readEditorHeight(): number {
  return clampEditorHeight(readNumber("ops.layout.editor") ?? EDITOR_DEFAULT);
}

export function persistEditorHeight(value: number): void {
  writeNumber("ops.layout.editor", clampEditorHeight(value));
}
