import { fileParse, MANIFEST, useFlowDocument, type Value } from "@/entities/flow";

/** Names that an expression may use as ${…}. */
export function useVariables(): string[] {
  const manifest = useFlowDocument((state) => state.files[MANIFEST] ?? "");
  const params = (fileParse(manifest).value.params ?? {}) as Value;
  return ["run.date", ...Object.keys(params).map((name) => `params.${name}`)];
}
