import { docsLlms } from "@/lib/source";

export const revalidate = false;
export const dynamicParams = false;

export async function GET(_: Request, { params }: RouteContext<"/llms.mdx/[...path]">) {
  return (await docsLlms.serve(`/${(await params).path.join("/")}`)) ?? new Response(null, { status: 404 });
}

export async function generateStaticParams() {
  const files = await docsLlms.files();
  // llms.txt and llms-full.txt of the whole site have routes of their own.
  return files
    .filter((file) => !/^\/llms(-full)?\.txt$/.test(file))
    .map((file) => ({ path: decodeURI(file).slice(1).split("/") }));
}
