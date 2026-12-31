import { CodeBlock as Frame, type CodeBlockProps, Pre } from "fumadocs-ui/components/codeblock";
import { type ComponentProps, useRef } from "react";

import { CopyButton } from "./CopyButton";

/** The button of a block without a title has the ground of the block, so that a long line ends in front of it. */
const CORNER = "absolute top-0 right-0 z-2 bg-fd-card py-2.5 ps-3 pe-2.5 empty:hidden";

/** Code with the button that copies it. Other controls, such as a choice of languages, come with `Actions`. */
export function CodeBlock({ children, allowCopy = true, Actions, title, ...props }: CodeBlockProps) {
  const code = useRef<HTMLElement>(null);
  const copy = () => navigator.clipboard.writeText(code.current?.querySelector("pre")?.textContent ?? "");
  const button = allowCopy === true && <CopyButton copy={copy} label="Copy the code" />;
  return (
    <Frame
      ref={code}
      title={title}
      {...props}
      Actions={({ className }) =>
        Actions ? Actions({ className, children: button }) : <div className={title ? className : CORNER}>{button}</div>
      }
    >
      {children}
    </Frame>
  );
}

/** What a page has as a code block. */
export const MarkdownCode = ({ children, ...props }: ComponentProps<"pre">) => (
  <CodeBlock {...(props as CodeBlockProps)}>
    <Pre>{children}</Pre>
  </CodeBlock>
);
