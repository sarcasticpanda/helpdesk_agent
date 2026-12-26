import { m, useReducedMotion } from "motion/react"

// Three dots that rise in turn while the guide "writes". It runs only while shown; with reduced motion the dots
// stay still. The label is for screen readers; the chat log around it announces it.
export function TypingIndicator({ label }: { label: string }) {
  const still = useReducedMotion() ?? false
  return (
    <span className="flex h-6 items-center gap-1 px-0.5">
      <span className="sr-only">{label}</span>
      {[0, 1, 2].map((dot) => (
        <m.span
          key={dot}
          aria-hidden="true"
          className="size-1.5 rounded-full bg-muted-foreground/70"
          animate={still ? undefined : { y: [0, -3.5, 0], opacity: [0.55, 1, 0.55] }}
          transition={still ? undefined : { duration: 0.9, repeat: Infinity, ease: "easeInOut", delay: dot * 0.15 }}
        />
      ))}
    </span>
  )
}
