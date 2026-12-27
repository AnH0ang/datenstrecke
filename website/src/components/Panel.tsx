import type { ReactNode } from "react";

type Props = { title: string; text: string; className: string; children: ReactNode };

/** Pictures on a sheet that cuts them off, with a caption below. */
export function Panel({ title, text, className, children }: Props) {
  return (
    <figure className={className}>
      <div className="relative h-84 overflow-hidden rounded-md border bg-secondary sm:h-96 [&>img]:absolute [&>img]:max-w-none [&>img]:rounded-md">
        {children}
      </div>
      <figcaption className="mt-5">
        <h3 className="text-heading font-heading">{title}</h3>
        <p className="mt-1.5 max-w-[34em]">{text}</p>
      </figcaption>
    </figure>
  );
}
