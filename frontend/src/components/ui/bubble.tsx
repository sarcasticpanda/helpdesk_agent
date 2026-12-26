import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

// From the shadcn/ui chat components (MIT), tuned for Deskline: 15px text, 14px corners with a tighter corner on the
// speaker's side, the customer in green and the support team on the card colour.
const bubbleVariants = cva(
  "group/bubble relative flex w-fit max-w-[85%] min-w-0 flex-col gap-1 data-[align=end]:self-end sm:max-w-[78%]",
  {
    variants: {
      variant: {
        default: "*:data-[slot=bubble-content]:bg-primary *:data-[slot=bubble-content]:text-primary-foreground",
        outline: "*:data-[slot=bubble-content]:border-border *:data-[slot=bubble-content]:bg-card *:data-[slot=bubble-content]:shadow-xs",
        muted: "*:data-[slot=bubble-content]:bg-muted *:data-[slot=bubble-content]:text-foreground",
      },
    },
    defaultVariants: { variant: "default" },
  }
)

function Bubble({
  variant = "default",
  align = "start",
  className,
  ...props
}: React.ComponentProps<"div"> & VariantProps<typeof bubbleVariants> & { align?: "start" | "end" }) {
  return <div data-slot="bubble" data-variant={variant} data-align={align} className={cn(bubbleVariants({ variant }), className)} {...props} />
}

function BubbleContent({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="bubble-content"
      className={cn(
        "w-fit max-w-full min-w-0 rounded-xl border border-transparent px-3.5 py-2.5 text-[0.9375rem] leading-relaxed whitespace-pre-wrap wrap-break-word group-data-[align=end]/bubble:self-end group-data-[align=end]/bubble:rounded-br-sm group-data-[align=start]/bubble:rounded-bl-sm",
        className
      )}
      {...props}
    />
  )
}

export { Bubble, BubbleContent }
