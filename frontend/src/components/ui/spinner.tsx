import { CircleNotchIcon } from "@phosphor-icons/react"

import { cn } from "@/lib/utils"

// Decorative: the button or line beside it says what is happening.
function Spinner({ className }: { className?: string }) {
  return <CircleNotchIcon aria-hidden="true" weight="bold" className={cn("size-4 animate-spin motion-reduce:animate-none", className)} />
}

export { Spinner }
