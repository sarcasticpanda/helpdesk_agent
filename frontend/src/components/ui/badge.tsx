import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

// Tags have 6px corners. Colour carries meaning with an icon and a word beside it: amber waits for the customer, the deeper green is resolved, red is a problem.
const badgeVariants = cva(
  "inline-flex w-fit shrink-0 items-center gap-1.5 rounded-sm border px-2 py-0.5 text-[0.8125rem] leading-5 font-medium whitespace-nowrap [&>svg]:pointer-events-none [&>svg]:size-3.5",
  {
    variants: {
      variant: {
        neutral: "border-border-strong bg-muted text-foreground",
        info: "border-accent-line bg-accent text-accent-foreground",
        warning: "border-warning-line bg-warning-bg text-warning",
        success: "border-success-line bg-success-bg text-success",
        danger: "border-danger-line bg-danger-bg text-destructive",
      },
    },
    defaultVariants: { variant: "neutral" },
  }
)

function Badge({ className, variant, ...props }: React.ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span data-slot="badge" data-variant={variant} className={cn(badgeVariants({ variant }), className)} {...props} />
}

export { Badge, badgeVariants }
