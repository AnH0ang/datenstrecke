import type { ReactNode } from "react";

/** A name of the project inside a sentence or a title, such as a branch. The mono font runs larger, so it is set smaller. */
export const Name = ({ children }: { children: ReactNode }) => (
  <span className="font-mono text-[0.93em] leading-none">{children}</span>
);

/** Something to type, inside a sentence. */
export const Code = ({ children }: { children: ReactNode }) => (
  <code className="rounded-sm bg-muted px-1 font-mono text-[0.86em] whitespace-nowrap">{children}</code>
);
