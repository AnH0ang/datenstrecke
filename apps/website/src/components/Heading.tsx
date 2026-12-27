import type { ReactNode } from "react";

export const TITLE = "max-w-[17em] text-title font-[780] text-balance";

/** The title of a section, with what it means below it. */
export function Heading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-[clamp(2rem,4vw,3.25rem)]">
      <h2 className={TITLE}>{title}</h2>
      {children && <p className="mt-5 max-w-[40em] text-[1.1875rem] text-pretty">{children}</p>}
    </div>
  );
}
