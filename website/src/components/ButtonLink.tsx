import type { ComponentProps } from "react";

const LOOKS = {
  main: "bg-main px-5.5 py-3 shadow-md",
  plain: "bg-secondary-background px-5.5 py-3 shadow-md",
  small: "bg-main px-4 py-1.5 text-[0.9375rem] shadow-sm",
};

/** A link that looks like a button of the Studio, and sinks into its shadow as one. */
export function ButtonLink({ look = "main", children, ...props }: ComponentProps<"a"> & { look?: keyof typeof LOOKS }) {
  return (
    <a
      {...props}
      className={`inline-block rounded-md border leading-tight font-bold transition-[translate,box-shadow] duration-100 hover:translate-0.5 hover:shadow-xs active:translate-1 active:shadow-none motion-reduce:transition-none ${LOOKS[look]}`}
    >
      {children}
    </a>
  );
}
