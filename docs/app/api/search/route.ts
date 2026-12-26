import { createFromSource } from "fumadocs-core/search/server";

import { source } from "@/lib/source";

export const revalidate = false;

/** The search index as a file. The browser loads it and searches in it. */
export const { staticGET: GET } = createFromSource(source, { language: "english" });
