import * as React from "react"

import { cn } from "@/lib/utils"

// 44px fields with a 16px font (phones don't zoom), a border that never changes width, and an inset focus ring.
export const fieldClasses =
  "w-full min-w-0 rounded-md border border-input bg-card text-base text-foreground shadow-xs outline-none transition-[background-color,border-color] duration-150 placeholder:text-muted-foreground hover:border-foreground/45 focus-visible:border-ring focus-visible:outline-2 focus-visible:-outline-offset-1 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-55 aria-invalid:border-destructive aria-invalid:focus-visible:outline-destructive"

function Input({ className, type, ...props }: React.ComponentProps<"input">) {
  return <input type={type} data-slot="input" className={cn(fieldClasses, "h-11 px-3", className)} {...props} />
}

export { Input }
