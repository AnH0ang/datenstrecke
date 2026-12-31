import { cn } from "cn"
import { Loader2Icon } from "lucide-react"

import { useLabels } from "@datenstrecke/ui/labels"

function Spinner({ className, ...props }: React.ComponentProps<"svg">) {
  const labels = useLabels()
  return (
    <Loader2Icon
      role="status"
      aria-label={labels.loading}
      className={cn("size-4 animate-spin", className)}
      {...props}
    />
  )
}

export { Spinner }
