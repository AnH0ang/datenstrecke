import { cn } from "cn";
import { useEffect, useRef } from "react";

import { useTheme } from "@/shared/lib/theme";

import { languageOf, monaco, OPTIONS } from "../model/monaco";

export type Marker = { line: number; message: string; severity: "error" | "warning" };

type Props = {
  /** Decides the language and the schema. */
  path: string;
  value: string;
  onChange?: (value: string) => void;
  readOnly?: boolean;
  markers?: Marker[];
  /** Scrolls to a line and points it out. */
  line?: number | undefined;
  onLine?: (line: number) => void;
  /** What the keys for running do, ⌘↵ or Ctrl+Enter. */
  onRun?: () => void;
  /** Names that are offered while typing, such as the datasets that a query can read. */
  names?: { name: string; detail: string }[];
  /** Breaks long lines, for a narrow place. */
  wrap?: boolean;
  className?: string;
};

export default function CodeEditor({
  path,
  value,
  onChange,
  readOnly = false,
  markers,
  line,
  onLine,
  onRun,
  names,
  wrap = false,
  className,
}: Props) {
  const host = useRef<HTMLDivElement>(null);
  const editor = useRef<monaco.editor.IStandaloneCodeEditor>(null);
  const latest = useRef({ onChange, onLine, onRun, names, quiet: false });
  latest.current.onChange = onChange;
  latest.current.onLine = onLine;
  latest.current.onRun = onRun;
  latest.current.names = names;
  const { dark } = useTheme();

  useEffect(() => {
    if (!host.current) return;
    const uri = monaco.Uri.parse(`file:///${crypto.randomUUID()}/${path}`);
    const model = monaco.editor.createModel(value, languageOf(path), uri);
    if (model.getLanguageId() === "python") model.updateOptions({ tabSize: 4, indentSize: 4 });
    const created = monaco.editor.create(host.current, { ...OPTIONS, model, readOnly });
    editor.current = created;
    created.onDidChangeModelContent(() => {
      if (!latest.current.quiet) latest.current.onChange?.(created.getValue());
    });
    created.onDidChangeCursorPosition((event) => {
      if (event.source !== "api") latest.current.onLine?.(event.position.lineNumber);
    });
    // The editor has a use of its own for these keys, so the shortcut of the page never sees them.
    if (latest.current.onRun)
      created.addAction({
        id: "studio.run",
        label: "Run",
        keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter],
        run: () => latest.current.onRun?.(),
      });
    const completion = monaco.languages.registerCompletionItemProvider(model.getLanguageId(), {
      provideCompletionItems: (asked, position) => {
        // The provider hears about every editor of the language.
        if (asked !== model) return { suggestions: [] };
        const word = model.getWordUntilPosition(position);
        const { lineNumber } = position;
        const range = new monaco.Range(lineNumber, word.startColumn, lineNumber, word.endColumn);
        return {
          suggestions: (latest.current.names ?? []).map(({ name, detail }) => ({
            label: { label: name, description: detail },
            insertText: name,
            kind: monaco.languages.CompletionItemKind.Variable,
            range,
          })),
        };
      },
    });
    return () => {
      completion.dispose();
      created.dispose();
      model.dispose();
    };
    // The text is followed by the effect below. A new path makes a new model.
    // oxlint-disable-next-line react/exhaustive-deps
  }, [path]);

  useEffect(() => {
    const current = editor.current;
    const model = current?.getModel();
    if (!current || !model || model.getValue() === value) return;
    // An edit from elsewhere, such as the canvas. It keeps the cursor and does not echo back.
    latest.current.quiet = true;
    model.pushEditOperations([], [{ range: model.getFullModelRange(), text: value }], () => null);
    latest.current.quiet = false;
  }, [value]);

  useEffect(() => editor.current?.updateOptions({ readOnly }), [readOnly]);
  useEffect(() => editor.current?.updateOptions({ wordWrap: wrap ? "on" : "off" }), [wrap, path]);
  useEffect(() => monaco.editor.setTheme(dark ? "studio-dark" : "studio-light"), [dark]);

  useEffect(() => {
    const model = editor.current?.getModel();
    if (!model) return;
    const severity = { error: monaco.MarkerSeverity.Error, warning: monaco.MarkerSeverity.Warning };
    monaco.editor.setModelMarkers(
      model,
      "studio",
      (markers ?? []).map((marker) => {
        const at = Math.min(Math.max(marker.line, 1), model.getLineCount());
        return {
          message: marker.message,
          severity: severity[marker.severity],
          startLineNumber: at,
          endLineNumber: at,
          startColumn: model.getLineFirstNonWhitespaceColumn(at) || 1,
          endColumn: model.getLineMaxColumn(at),
        };
      }),
    );
  }, [markers, path]);

  useEffect(() => {
    if (!line || !editor.current) return;
    editor.current.revealLineInCenterIfOutsideViewport(line);
    if (!editor.current.hasTextFocus()) editor.current.setPosition({ lineNumber: line, column: 1 });
  }, [line, path]);

  return <div ref={host} className={cn("h-full min-h-0 w-full", className)} />;
}
