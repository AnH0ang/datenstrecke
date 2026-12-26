// Only the editor and the languages of a project. The whole package brings eight megabytes of language services along.
import "monaco-editor/features/register.all";
import "monaco-editor/languages/definitions/ini/register";
import "monaco-editor/languages/definitions/markdown/register";
import "monaco-editor/languages/definitions/python/register";
import "monaco-editor/languages/definitions/sql/register";
import "monaco-editor/languages/definitions/yaml/register";
import "monaco-editor/languages/features/json/register";
import * as monaco from "monaco-editor/editor";
import EditorWorker from "monaco-editor/editor/editor.worker?worker";
import JsonWorker from "monaco-editor/languages/features/json/json.worker?worker";
import { configureMonacoYaml } from "monaco-yaml";

import YamlWorker from "./yaml.worker?worker";

window.MonacoEnvironment = { getWorker: (_, label) => (label === "json" ? new JsonWorker() : new EditorWorker()) };

/** Monaco takes a started worker since 0.55. monaco-yaml still describes one, so this starts it with its data. */
function yamlWorkerCreate({ createData }: { createData?: unknown }) {
  const worker = new YamlWorker();
  worker.postMessage("ignore");
  worker.postMessage(createData);
  return monaco.editor.createWebWorker({ worker });
}
const adapted = {
  ...monaco,
  editor: { ...monaco.editor, createWebWorker: yamlWorkerCreate },
} as unknown as typeof monaco;

// Completion and validation come from the same JSON Schema that the server uses.
configureMonacoYaml(adapted, {
  enableSchemaRequest: true,
  yamlVersion: "1.2",
  schemas: [
    { uri: `${window.location.origin}/api/v1/schema/flow.json`, fileMatch: ["**/flows/*.yaml"] },
    { uri: `${window.location.origin}/api/v1/schema/manifest.json`, fileMatch: ["**/datenstrecke.yaml"] },
  ],
});

for (const [name, base] of [
  ["studio-light", "vs"],
  ["studio-dark", "vs-dark"],
] as const) {
  monaco.editor.defineTheme(name, {
    base,
    inherit: true,
    rules: [],
    colors:
      base === "vs"
        ? { "editor.background": "#ffffff", "editorLineNumber.foreground": "#a1a1a1" }
        : { "editor.background": "#0a0a0a", "editorLineNumber.foreground": "#525252" },
  });
}

export const OPTIONS: monaco.editor.IStandaloneEditorConstructionOptions = {
  automaticLayout: true,
  minimap: { enabled: false },
  fontFamily: '"Geist Mono Variable", ui-monospace, monospace',
  fontSize: 13,
  lineHeight: 20,
  scrollBeyondLastLine: false,
  renderLineHighlight: "line",
  padding: { top: 12, bottom: 12 },
  tabSize: 2,
  fixedOverflowWidgets: true,
  overviewRulerLanes: 0,
  // YAML counts plain values and half-typed keys as strings.
  // Tab takes a suggestion. Enter would replace a complete name such as `features` with a longer one.
  acceptSuggestionOnEnter: "off",
  wordBasedSuggestions: "off",
  quickSuggestions: { other: true, strings: true, comments: false },
};

export const languageOf = (path: string) => {
  const extension = path.split(".").at(-1) ?? "";
  return (
    { yaml: "yaml", yml: "yaml", py: "python", sql: "sql", json: "json", md: "markdown", toml: "ini", lock: "ini" }[
      extension
    ] ?? "plaintext"
  );
};

export { monaco };
