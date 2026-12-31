import { Link } from "@tanstack/react-router";
import { cn } from "cn";

const LINK = "underline-offset-4 hover:underline";

/** Below every page, because the law wants them to be found from everywhere. */
export const LegalLinks = ({ className }: { className?: string }) => (
  <nav aria-label="Legal" className={cn("flex flex-wrap gap-x-7 gap-y-3 text-sm", className)}>
    <Link to="/imprint/" className={LINK}>
      Imprint
    </Link>
    <Link to="/privacy/" className={LINK}>
      Privacy policy
    </Link>
  </nav>
);
