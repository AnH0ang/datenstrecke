import { cn } from "cn";
import { createContext, memo, type ReactNode, useContext } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { textOf } from "@/shared/lib/text";

const PROSE =
  "space-y-2 text-sm wrap-break-word [&_a]:underline [&_blockquote]:border-l-4 [&_blockquote]:pl-3 [&_code]:font-mono [&_code]:text-[0.8125rem] [&_h1]:font-bold [&_h2]:font-bold [&_h3]:font-bold [&_li]:my-0.5 [&_ol]:list-decimal [&_ol]:pl-5 [&_pre]:overflow-auto [&_pre]:rounded-md [&_pre]:border [&_pre]:bg-secondary-background [&_pre]:p-2 [&_table]:text-xs [&_td]:border [&_td]:px-2 [&_td]:py-1 [&_th]:border [&_th]:px-2 [&_th]:py-1 [&_ul]:list-disc [&_ul]:pl-5";

/** For a page of its own, such as a README: headings that are larger than the text, and more room. */
const PAGE =
  "space-y-4 [&_h1]:text-xl [&_h1]:font-extrabold [&_h2]:border-b-(length:--line) [&_h2]:border-border/20 [&_h2]:pt-2 [&_h2]:pb-1 [&_h2]:text-lg [&_h3]:text-base [&_table]:text-sm [&_td]:px-3 [&_td]:py-1.5 [&_th]:px-3 [&_th]:py-1.5 [&_th]:text-left";

const LINKED = /^([a-z][a-z0-9+.-]*:|\/\/)/i;

/** A link that leads out of the Studio, to a page or to a person. */
const isOutside = (href: string) => LINKED.test(href);

/** Whether a text stands in a link, where a name cannot be another one. */
const InLink = createContext(false);

function Code({ children, name }: { children?: ReactNode; name: Props["name"] }) {
  const linked = useContext(InLink);
  return (!linked && name?.(textOf(children))) || <code>{children}</code>;
}

type Props = {
  text: string;
  page?: boolean;
  className?: string;
  /** A link that leads to something in the project. Without it, or when it gives nothing, only the text is shown. */
  link?: (href: string, children: ReactNode) => ReactNode;
  /** What a name in backticks turns into. When it gives nothing, it stays as it is. */
  name?: (text: string) => ReactNode;
};

/**
 * Text that somebody has written as Markdown. HTML in it is shown as text, or left out on a page, where it is a comment
 * or a layout for another site. A picture is only its description, because its address could tell another server who
 * looks at the page.
 */
export const Markdown = memo(function Markdown({ text, page, className, link, name }: Props) {
  const components: Components = {
    a: ({ href = "", children }) => {
      const inner = <InLink value>{children}</InLink>;
      return isOutside(href) ? (
        <a href={href} target="_blank" rel="noreferrer">
          {inner}
        </a>
      ) : (
        (link?.(href, inner) ?? inner)
      );
    },
    code: ({ children }) => <Code name={name}>{children}</Code>,
    img: ({ alt }) => <>{alt}</>,
  };
  return (
    <div className={cn(PROSE, page && PAGE, className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml={page ?? false} components={components}>
        {text}
      </ReactMarkdown>
    </div>
  );
});

const INLINE = ["em", "strong", "del", "code"];
const CODE: Components = { code: ({ children }) => <code className="font-mono text-[0.93em]">{children}</code> };

/** The same on one line, for a row of a table. It has no links, because the row is one already. */
export const MarkdownLine = memo(function MarkdownLine({ text }: { text: string }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} allowedElements={INLINE} unwrapDisallowed components={CODE}>
      {text}
    </ReactMarkdown>
  );
});
