import { notFound } from "@tanstack/react-router";
import { createIsomorphicFn } from "@tanstack/react-start";

import { DOCS, sitePath, siteUrl } from "@/shared/config";
import { pictureAddress, source } from "@/shared/source";

async function treeRead() {
  return { tree: await source.serializePageTree(source.getPageTree()) };
}

function pageRead(address: string) {
  const page = source.getPage(address.split("/").filter(Boolean));
  if (!page) return undefined;
  const { title, description } = page.data;
  return { path: page.path, url: page.url, title, description, picture: pictureAddress(page.slugs) };
}

export type PageTree = Awaited<ReturnType<typeof treeRead>>;
export type PageInfo = NonNullable<ReturnType<typeof pageRead>>;

/** The build writes each answer to a file, which the browser gets when a reader goes to another page. */
export async function dataAnswer({ request }: { request: Request }) {
  const address = sitePath(request).replace(/\.json$/, "");
  const data = address === "/navigation" ? await treeRead() : pageRead(address.slice(DOCS.length));
  return data ? Response.json(data) : new Response(null, { status: 404 });
}

async function dataGet(address: string): Promise<unknown> {
  const response = await fetch(siteUrl(`${address}.json`));
  if (!response.ok) throw notFound();
  return response.json();
}

export const pageTreeGet = createIsomorphicFn()
  .server(treeRead)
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
