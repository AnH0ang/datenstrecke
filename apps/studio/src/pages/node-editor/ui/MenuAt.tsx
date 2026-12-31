import type { ReactNode } from "react";

import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@datenstrecke/ui/components/dropdown-menu";

export type Place = { left: number; top: number; width: number; height: number };

/** An open menu below a place on the screen, such as a cell or the pointer. */
export function MenuAt({ at, onClose, children }: { at: Place; onClose: () => void; children: ReactNode }) {
  const { left, top, width, height } = at;
  return (
    <DropdownMenu open onOpenChange={(open) => !open && onClose()}>
      <DropdownMenuTrigger asChild>
        <span aria-hidden className="pointer-events-none fixed" style={{ left, top, width, height }} />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-w-96 min-w-44">
        {children}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
