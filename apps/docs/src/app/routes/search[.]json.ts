import { createFileRoute } from "@tanstack/react-router";
import { createFromSource } from "fumadocs-core/search/server";

import { source } from "@/shared/source";

const search = createFromSource(source, {
  language: "english",
  // Nothing sorts the results by a field, and the tables for it are half of the file.
  sort: { enabled: false },
  buildIndex: async (page) => {
    const { title, description } = page.data;
    const found = { id: page.url, url: page.url, title, description, tag: page.type };
    // The fields of an operation are the same words many times over, so its name and what it does are enough.
    if (page.type === "api")
      return {
        ...found,
        structuredData: { headings: [], contents: [{ heading: undefined, content: description ?? "" }] },
      };
    return { ...found, structuredData: await page.data.structuredData() };
  },
});

export const Route = createFileRoute("/search.json")({ server: { handlers: { GET: () => search.staticGET() } } });
