import { cn } from "cn"
import {
  CircleCheckIcon,
  InfoIcon,
  Loader2Icon,
  OctagonXIcon,
  TriangleAlertIcon,
  XIcon,
} from "lucide-react"
import { Toaster as Sonner, type ToasterProps } from "sonner"

import { buttonVariants } from "@datenstrecke/ui/components/button"

// The library brings a look of its own that no layer can overrule. Without it, only its places and movements are left,
// and the colours of the app follow the theme by themselves.
const Toaster = ({ className, toastOptions, ...props }: ToasterProps) => (
  <Sonner
    className={cn("font-sans!", className)}
    icons={{
      success: <CircleCheckIcon className="size-4" />,
      info: <InfoIcon className="size-4" />,
      warning: <TriangleAlertIcon className="size-4" />,
      error: <OctagonXIcon className="size-4" />,
      loading: <Loader2Icon className="size-4 animate-spin" />,
      close: <XIcon className="size-4" />,
    }}
    toastOptions={{
      ...toastOptions,
      unstyled: true,
      classNames: {
        toast:
          "grid w-(--width) grid-cols-[auto_1fr_auto] items-start gap-x-3 rounded-lg border p-3 text-sm shadow-md focus-visible:ring-2! focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background data-[expanded=false]:data-[front=false]:*:opacity-0",
        default: "bg-card text-card-foreground",
        loading: "bg-card text-card-foreground",
        success: "on-bright bg-success",
        info: "on-bright bg-info",
        warning: "on-bright bg-warning",
        error: "on-bright bg-destructive",
        icon: "relative col-start-1 row-start-1 flex size-7 items-center justify-center rounded-sm border bg-secondary-background",
        content: "col-start-2 row-start-1 grid min-w-0 gap-0.5 py-1",
        title: "font-bold",
        description: "text-muted-foreground",
        actionButton: cn(
          buttonVariants({ variant: "outline", size: "sm" }),
          "col-start-2 mt-2 mb-1 justify-self-start"
        ),
        closeButton:
          "col-start-3 row-start-1 flex size-7 items-center justify-center rounded-sm border border-transparent transition-colors outline-none hover:border-border hover:on-main focus-visible:ring-2 focus-visible:ring-ring",
        ...toastOptions?.classNames,
      },
    }}
    {...props}
  />
)

export { Toaster }
