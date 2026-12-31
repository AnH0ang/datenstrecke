import { createFileRoute } from "@tanstack/react-router";
import { createFromSource } from "fumadocs-core/search/server";

import { source } from "@/shared/source";

// Nothing sorts the results by a field, and the tables for it are half of the file.
const search = createFromSource(source, { language: "english", sort: { enabled: false } });

export const Route = createFileRoute("/search.json")({ server: { handlers: { GET: () => search.staticGET() } } });
