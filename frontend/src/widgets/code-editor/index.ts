import { lazy } from "react";

/** Monaco, loaded with the first editor. */
export const CodeEditor = lazy(() => import("./ui/CodeEditor"));
export const DiffView = lazy(() => import("./ui/DiffView"));
export { SourceEditor } from "./ui/SourceEditor";
