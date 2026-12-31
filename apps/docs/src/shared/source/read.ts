import { DOCS, sitePath } from "@/shared/config";
import { pictureAddress } from "@/shared/content";

import { openapiDocument } from "./openapi";
import { source } from "./source";

export async function treeRead() {
  return { tree: await source.serializePageTree(source.getPageTree()) };
}

export function pageRead(address: string) {
  const page = source.getPage(address.split("/").filter(Boolean));
  if (!page) return undefined;
  const { title, description } = page.data;
  const shared = { path: page.path, url: page.url, title: title ?? "", description };
  if (page.type === "api")
    return { ...shared, kind: "api" as const, picture: pictureAddress([]), operation: page.data.getOpenAPIPageProps() };
  const changed = page.data.lastModified?.toISOString();
  return { ...shared, kind: "text" as const, picture: pictureAddress(page.slugs), changed };
}

export const schemaRead = openapiDocument;

/** The build writes each answer to a file, which the browser gets when a reader goes to another page. */
export async function dataAnswer({ request }: { request: Request }) {
  const address = sitePath(request).replace(/\.json$/, "");
  const data = address === "/navigation" ? await treeRead() : pageRead(address.slice(DOCS.length));
  return data ? Response.json(data) : new Response(null, { status: 404 });
}

export const schemaAnswer = async () => Response.json(await schemaRead());

export type PageTree = Awaited<ReturnType<typeof treeRead>>;
export type PageInfo = NonNullable<ReturnType<typeof pageRead>>;
export type Schema = Awaited<ReturnType<typeof schemaRead>>;
