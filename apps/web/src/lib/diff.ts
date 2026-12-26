export type DiffLineKind = "added" | "removed" | "context" | "hunk" | "meta";

export interface DiffLine {
  kind: DiffLineKind;
  text: string;
  oldNumber: number | null;
  newNumber: number | null;
}

export interface DiffHunk {
  header: string;
  lines: DiffLine[];
}

export interface DiffFile {
  path: string;
  oldPath: string;
  newPath: string;
  hunks: DiffHunk[];
  isNew: boolean;
  isDeleted: boolean;
}

export interface DiffSummary {
  files: number;
  additions: number;
  deletions: number;
}

export type DiffLanguage =
  | "python"
  | "javascript"
  | "typescript"
  | "json"
  | "yaml"
  | "shell"
  | "text";

export interface DiffToken {
  text: string;
  kind: "keyword" | "string" | "comment" | "number" | "plain";
}

const KEYWORDS = new Set([
  "def",
  "class",
  "return",
  "if",
  "else",
  "elif",
  "for",
  "while",
  "import",
  "from",
  "as",
  "with",
  "try",
  "except",
  "raise",
  "const",
  "let",
  "var",
  "function",
  "export",
  "import",
  "interface",
  "type",
  "async",
  "await",
  "true",
  "false",
  "null",
  "None",
  "True",
  "False",
]);

export function languageForPath(path: string): DiffLanguage {
  const value = path.toLowerCase();
  if (value.endsWith(".py") || value.endsWith(".pyi")) return "python";
  if (value.endsWith(".ts") || value.endsWith(".tsx")) return "typescript";
  if (value.endsWith(".js") || value.endsWith(".jsx") || value.endsWith(".mjs")) return "javascript";
  if (value.endsWith(".json") || value.endsWith(".jsonc")) return "json";
  if (value.endsWith(".yaml") || value.endsWith(".yml")) return "yaml";
  if (value.endsWith(".sh") || value.endsWith(".bash")) return "shell";
  return "text";
}

function classifyToken(token: string, language: DiffLanguage): DiffToken["kind"] {
  if (token.startsWith("#") || token.startsWith("//")) return "comment";
  if (token.startsWith('"') || token.startsWith("'") || token.startsWith("`")) return "string";
  if (/^\d/.test(token)) return "number";
  if (language !== "text" && language !== "json" && language !== "yaml" && KEYWORDS.has(token)) {
    return "keyword";
  }
  return "plain";
}

export function highlightTokens(line: string, language: DiffLanguage): DiffToken[] {
  const tokens: DiffToken[] = [];
  const pattern = /(#.*$|\/\/.*$|"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`|\b[A-Za-z_][A-Za-z0-9_]*\b|\b\d+(?:\.\d+)?\b)/g;
  let cursor = 0;
  for (const match of line.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > cursor) {
      tokens.push({ text: line.slice(cursor, index), kind: "plain" });
    }
    tokens.push({ text: match[0], kind: classifyToken(match[0], language) });
    cursor = index + match[0].length;
  }
  if (cursor < line.length) {
    tokens.push({ text: line.slice(cursor), kind: "plain" });
  }
  return tokens;
}

function parseHeader(line: string): { oldStart: number; newStart: number } {
  const match = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
  return {
    oldStart: match ? Number(match[1]) : 1,
    newStart: match ? Number(match[2]) : 1,
  };
}

export function parseUnifiedDiff(diff: string): DiffFile[] {
  const files: DiffFile[] = [];
  let current: DiffFile | null = null;
  let hunk: DiffHunk | null = null;
  let oldNumber = 0;
  let newNumber = 0;

  for (const raw of String(diff || "").split(/\r?\n/)) {
    if (raw.startsWith("diff --git ")) {
      current = {
        path: "",
        oldPath: "",
        newPath: "",
        hunks: [],
        isNew: false,
        isDeleted: false,
      };
      files.push(current);
      hunk = null;
      continue;
    }
    if (!current) {
      current = {
        path: "",
        oldPath: "",
        newPath: "",
        hunks: [],
        isNew: false,
        isDeleted: false,
      };
      files.push(current);
    }
    if (raw.startsWith("--- ")) {
      current.oldPath = raw.slice(4).split("\t")[0].replace(/^a\//, "");
      current.isDeleted = raw.includes("/dev/null");
      continue;
    }
    if (raw.startsWith("+++ ")) {
      current.newPath = raw.slice(4).split("\t")[0].replace(/^b\//, "");
      current.isNew = raw.includes("/dev/null");
      current.path = current.newPath === "/dev/null" ? current.oldPath : current.newPath;
      continue;
    }
    if (raw.startsWith("@@")) {
      const start = parseHeader(raw);
      oldNumber = start.oldStart;
      newNumber = start.newStart;
      hunk = { header: raw, lines: [] };
      current.hunks.push(hunk);
      continue;
    }
    if (!hunk) {
      continue;
    }
    if (raw.startsWith("+")) {
      hunk.lines.push({
        kind: "added",
        text: raw.slice(1),
        oldNumber: null,
        newNumber: newNumber++,
      });
    } else if (raw.startsWith("-")) {
      hunk.lines.push({
        kind: "removed",
        text: raw.slice(1),
        oldNumber: oldNumber++,
        newNumber: null,
      });
    } else if (raw.startsWith("\\")) {
      hunk.lines.push({ kind: "meta", text: raw, oldNumber: null, newNumber: null });
    } else {
      const text = raw.startsWith(" ") ? raw.slice(1) : raw;
      hunk.lines.push({ kind: "context", text, oldNumber: oldNumber++, newNumber: newNumber++ });
    }
  }
  return files.filter((file) => file.path || file.hunks.length > 0);
}

export function summarizeDiff(files: DiffFile[]): DiffSummary {
  let additions = 0;
  let deletions = 0;
  for (const file of files) {
    for (const hunk of file.hunks) {
      for (const line of hunk.lines) {
        if (line.kind === "added") additions += 1;
        if (line.kind === "removed") deletions += 1;
      }
    }
  }
  return { files: files.length, additions, deletions };
}
