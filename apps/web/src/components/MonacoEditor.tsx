import Editor, { type BeforeMount, type OnMount } from "@monaco-editor/react";
import type { ThemeName } from "@ops/contracts";
import { ACCENTS, THEME_META, THEME_TOKENS, type AccentName } from "@ops/shared";
import { useEffect, useRef } from "react";
import { useTheme } from "../lib/theme-context";
import "../lib/monaco";
import { Spinner } from "./ui";

type Monaco = Parameters<BeforeMount>[0];
type MonacoEditorInstance = Parameters<OnMount>[0];

export interface EditorMarker {
  line: number;
  column: number;
  endLine?: number;
  endColumn?: number;
  message: string;
  severity: "error" | "warning";
}

function applyMarkers(
  monaco: Monaco,
  editor: MonacoEditorInstance,
  markers: EditorMarker[],
): void {
  const model = editor.getModel();
  if (!model) {
    return;
  }
  monaco.editor.setModelMarkers(
    model,
    "ops",
    markers.map((marker) => ({
      severity:
        marker.severity === "error" ? monaco.MarkerSeverity.Error : monaco.MarkerSeverity.Warning,
      message: marker.message,
      startLineNumber: Math.max(1, marker.line),
      startColumn: Math.max(1, marker.column),
      endLineNumber: Math.max(1, marker.endLine ?? marker.line),
      endColumn: Math.max(1, marker.endColumn ?? marker.column + 1),
    })),
  );
}

function defineOpsTheme(monaco: Monaco, theme: ThemeName, accent: AccentName): string {
  const tokens = THEME_TOKENS[theme];
  const accentTokens = ACCENTS[accent];
  const id = `ops-${theme}-${accent}`;
  const strip = (color: string) => color.replace("#", "");
  monaco.editor.defineTheme(id, {
    base: THEME_META[theme].mode === "dark" ? "vs-dark" : "vs",
    inherit: true,
    rules: [
      { token: "comment", foreground: strip(tokens.muted) },
      { token: "keyword", foreground: strip(accentTokens.color) },
      { token: "string", foreground: strip(tokens.ok) },
      { token: "number", foreground: strip(tokens.warn) },
    ],
    colors: {
      "editor.background": tokens.surface,
      "editor.foreground": tokens.text,
      "editor.lineHighlightBackground": tokens.surfaceAlt,
      "editorLineNumber.foreground": tokens.muted,
      "editorLineNumber.activeForeground": accentTokens.color,
      "editorCursor.foreground": accentTokens.color,
      "editor.selectionBackground": `${accentTokens.color}55`,
      "editorWidget.background": tokens.surfaceAlt,
      "editorWidget.border": tokens.border,
      "editorSuggestWidget.background": tokens.surfaceAlt,
      "editorSuggestWidget.border": tokens.border,
      "editorSuggestWidget.foreground": tokens.text,
      "editorGutter.background": tokens.surface,
      "editorWhitespace.foreground": tokens.border,
    },
  });
  return id;
}

export function MonacoEditor({
  value,
  language,
  onChange,
  height = "440px",
  readOnly = false,
  path,
  markers = [],
  revealLine = null,
}: {
  value: string;
  language: string;
  onChange?: (value: string) => void;
  height?: string;
  readOnly?: boolean;
  path?: string;
  markers?: EditorMarker[];
  revealLine?: number | null;
}) {
  const { theme, accent } = useTheme();
  const monacoRef = useRef<Monaco | null>(null);
  const editorRef = useRef<MonacoEditorInstance | null>(null);
  const themeId = `ops-${theme}-${accent}`;

  const handleBeforeMount: BeforeMount = (monaco) => {
    monacoRef.current = monaco;
    defineOpsTheme(monaco, theme, accent);
  };

  const handleMount: OnMount = (editor, monaco) => {
    monacoRef.current = monaco;
    editorRef.current = editor;
    monaco.editor.setTheme(themeId);
    applyMarkers(monaco, editor, markers);
    if (revealLine) {
      editor.revealLineInCenter(revealLine);
      editor.setPosition({ lineNumber: revealLine, column: 1 });
    }
  };

  useEffect(() => {
    const monaco = monacoRef.current;
    if (!monaco) {
      return;
    }
    const id = defineOpsTheme(monaco, theme, accent);
    monaco.editor.setTheme(id);
  }, [theme, accent]);

  useEffect(() => {
    const monaco = monacoRef.current;
    const editor = editorRef.current;
    if (!monaco || !editor) {
      return;
    }
    applyMarkers(monaco, editor, markers);
  }, [markers, value, path]);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor || !revealLine) {
      return;
    }
    editor.revealLineInCenter(revealLine);
    editor.setPosition({ lineNumber: revealLine, column: 1 });
  }, [revealLine, path]);

  return (
    <div className="overflow-hidden rounded-ops border border-ops-border">
      <Editor
        height={height}
        language={language}
        value={value}
        path={path}
        theme={themeId}
        beforeMount={handleBeforeMount}
        onMount={handleMount}
        onChange={(next) => onChange?.(next ?? "")}
        loading={<Spinner label="Loading editor…" />}
        options={{
          readOnly,
          minimap: { enabled: false },
          fontSize: 13,
          lineHeight: 20,
          wordWrap: "on",
          scrollBeyondLastLine: false,
          automaticLayout: true,
          padding: { top: 12, bottom: 12 },
          tabSize: 2,
          renderWhitespace: "selection",
          smoothScrolling: true,
          accessibilitySupport: "auto",
        }}
      />
    </div>
  );
}
