import { lazy } from "react";

import { monacoTexts } from "./model/texts";

/** Monaco, loaded with the first editor. */
export const CodeEditor = lazy(() => monacoTexts().then(() => import("./ui/CodeEditor")));
export const DiffView = lazy(() => monacoTexts().then(() => import("./ui/DiffView")));
export { SourceEditor } from "./ui/SourceEditor";
