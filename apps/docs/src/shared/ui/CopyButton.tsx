import { Button } from "@datenstrecke/ui/components/button";
import { useCopyButton } from "fumadocs-ui/utils/use-copy-button";
import { CheckIcon, CopyIcon } from "lucide-react";
import type { ReactNode } from "react";

type CopyButtonProps = { copy: () => Promise<void>; label: string; className?: string; children?: ReactNode };

/** Copies something, and shows for a moment that it has. Without a text, it is only its icon. */
export function CopyButton({ copy, label, className, children }: CopyButtonProps) {
  const [copied, onClick] = useCopyButton(copy);
  return (
    <Button
      variant="outline"
      size={children ? "sm" : "icon-xs"}
      aria-label={copied ? "Copied" : label}
      onClick={onClick}
      className={className}
    >
      {copied ? <CheckIcon /> : <CopyIcon />}
      {children}
    </Button>
  );
}
