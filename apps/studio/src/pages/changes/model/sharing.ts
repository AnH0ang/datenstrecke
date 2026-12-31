import { t } from "@lingui/core/macro";

import { type Files, graphDerive } from "@/entities/flow";
import type { ChangeGetOutput } from "@/shared/api";

/** A dataset with the projects that may read it from now on. */
export type Shared = { dataset: string; projects: string[] };

const EVERY = t`every project`;

const readersOf = (value: unknown) => (value === true ? [EVERY] : Array.isArray(value) ? value.map(String) : []);

/** Who gets to read what, once the branch is published, and may not do so today. */
export function newlyShared(files: Pick<ChangeGetOutput["files"][number], "path" | "before" | "after">[]): Shared[] {
  const side = (which: "before" | "after") => {
    const texts: Files = Object.fromEntries(files.map((file) => [file.path, file[which] ?? ""]));
    return new Map(
      graphDerive(texts)
        .nodes.filter((node) => node.role === "dataset")
        .map((node) => [node.name, readersOf(node.value.shared)]),
    );
  };
  const before = side("before");
  return [...side("after")].flatMap(([dataset, projects]) => {
    const known = before.get(dataset) ?? [];
    const added = known.includes(EVERY) ? [] : projects.filter((project) => !known.includes(project));
    return added.length ? [{ dataset, projects: added }] : [];
  });
}
