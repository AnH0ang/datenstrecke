import type { ComponentProps } from "react";

export function TextLink({ className = "", children, ...props }: ComponentProps<"a">) {
  return (
    <a {...props} className={`text-info-ink underline decoration-[1.5px] underline-offset-[0.2em] ${className}`}>
      {children}
    </a>
  );
}
