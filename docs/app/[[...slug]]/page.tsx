import {
  DocsBody,
  DocsDescription,
  DocsPage,
  DocsTitle,
  MarkdownCopyButton,
  ViewOptionsPopover,
} from "fumadocs-ui/layouts/notebook/page";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { mdxComponents } from "@/components/mdx";
import { siteUrl } from "@/lib/site";
import { source } from "@/lib/source";

type Props = PageProps<"/[[...slug]]">;

async function pageOf({ params }: Props) {
  return source.getPage((await params).slug) ?? notFound();
}

export default async function Page(props: Props) {
  const page = await pageOf(props);
  const { body: Content, toc } = await page.data.load();
  const markdownUrl = `/llms.mdx${page.url === "/" ? "/index" : page.url}.md`;
  return (
    <DocsPage toc={toc}>
      <DocsTitle>{page.data.title}</DocsTitle>
      <DocsDescription className="mb-0">{page.data.description}</DocsDescription>
      <div className="flex items-center gap-2 border-b pb-6">
        <MarkdownCopyButton markdownUrl={markdownUrl} />
        <ViewOptionsPopover markdownUrl={markdownUrl} />
      </div>
      <DocsBody>
        <Content components={mdxComponents} />
      </DocsBody>
    </DocsPage>
  );
}

export function generateStaticParams() {
  return source.generateParams();
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const { url, data } = await pageOf(props);
  return {
    title: data.title,
    description: data.description,
    alternates: { canonical: `${siteUrl}${url.replace(/\/$/, "")}/` },
  };
}
