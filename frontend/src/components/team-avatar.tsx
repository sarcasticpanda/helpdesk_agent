import { HeadsetIcon } from "@phosphor-icons/react"

import { cn } from "@/lib/utils"

// The support team's side of the conversation. Never a person's name or face: the server removes staff names.
export function TeamAvatar({ className }: { className?: string }) {
  return (
    <span aria-hidden="true" className={cn("grid size-8 shrink-0 place-items-center rounded-full border border-border bg-card text-foreground shadow-xs", className)}>
      <HeadsetIcon weight="duotone" className="size-[1.125rem]" />
    </span>
  )
}

export function BrandMark({ className }: { className?: string }) {
  return (
    <span aria-hidden="true" className={cn("grid size-7 shrink-0 place-items-center rounded-md bg-linear-to-br from-brand-from to-brand-to text-[0.9375rem] font-semibold text-white shadow-xs", className)}>
      D
    </span>
  )
}
