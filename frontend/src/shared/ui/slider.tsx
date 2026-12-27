"use client"

import * as React from "react"
import { cn } from "cn"
import { Slider as SliderPrimitive } from "radix-ui"

function Slider({
  className,
  "aria-label": label,
  "aria-valuetext": text,
  ...props
}: React.ComponentProps<typeof SliderPrimitive.Root> & {
  "aria-valuetext"?: string | undefined
}) {
  return (
    <SliderPrimitive.Root
      data-slot="slider"
      className={cn(
        "relative flex w-full touch-none items-center select-none data-disabled:opacity-50",
        className
      )}
      {...props}
    >
      <SliderPrimitive.Track
        data-slot="slider-track"
        className="relative h-3 w-full grow overflow-hidden rounded-full border bg-secondary-background"
      >
        <SliderPrimitive.Range
          data-slot="slider-range"
          className="absolute h-full bg-main"
        />
      </SliderPrimitive.Track>
      <SliderPrimitive.Thumb
        data-slot="slider-thumb"
        aria-label={label}
        aria-valuetext={text}
        className="block size-5 shrink-0 cursor-grab rounded-full border bg-white ring-offset-background transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:outline-hidden active:cursor-grabbing"
      />
    </SliderPrimitive.Root>
  )
}

export { Slider }
