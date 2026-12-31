import { notFound } from "@tanstack/react-router";
import { createIsomorphicFn } from "@tanstack/react-start";

import { DOCS, siteUrl } from "@/shared/config";
import type { PageInfo, PageTree, Schema } from "@/shared/source";
import { pageRead, schemaRead, treeRead } from "@/shared/source";

async function dataGet(address: string): Promise<unknown> {
  const response = await fetch(siteUrl(`${address}.json`));
  if (!response.ok) throw notFound();
  return response.json();
}

// The build reads the pages, and the browser the files that the build has written.

export const pageTreeGet = createIsomorphicFn()
  .server(() => treeRead())
  .client(async () => (await dataGet("/navigation")) as PageTree);

export const pageGet = createIsomorphicFn()
  .server((address: string) => {
    const page = pageRead(address);
    if (!page) throw notFound();
    return page;
  })
  .client(
    async (address: string) => (await dataGet([DOCS, ...address.split("/").filter(Boolean)].join("/"))) as PageInfo,
  );

/** The schema that all pages of the API share. */
export const schemaGet = createIsomorphicFn()
  .server(() => schemaRead())
  .client(async () => (await dataGet("/openapi")) as Schema);
