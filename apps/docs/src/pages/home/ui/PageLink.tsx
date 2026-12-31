import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";

export const LINK = "font-semibold underline decoration-main decoration-2 underline-offset-4 hover:decoration-4";

/** A link to a page of the documentation. */
export const PageLink = ({ page, children }: { page: string; children: ReactNode }) => (
  <Link to="/docs/$/" params={{ _splat: page }} className={LINK}>
    {children}
  </Link>
);
