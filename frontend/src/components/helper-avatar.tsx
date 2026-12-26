import { useEffect, useId, useState } from "react"
import { AnimatePresence, m, useReducedMotion } from "motion/react"
import { CheckIcon } from "@phosphor-icons/react"

import { cn } from "@/lib/utils"

// The Deskline guide: a green speech bubble with a face. It is decoration (the name beside it says who it is),
// so screen readers skip it.
//
// Motion budget: a blink every few seconds is the only idle movement. It waves once when it greets, looks aside
// while it "writes", and has one short success moment. With reduced motion it never moves: moods switch at once.

export type Mood = "idle" | "wave" | "typing" | "success"

const SIZES = { sm: "size-8", md: "size-10", lg: "size-14" } as const
const HEAD = "M14 4H34a10 10 0 0 1 10 10v16a10 10 0 0 1-10 10H19l-8 6.5V39.3A10 10 0 0 1 4 30V14A10 10 0 0 1 14 4Z"
const EASE = [0.2, 0, 0, 1] as const

function useBlink(enabled: boolean): number {
  const [blinks, setBlinks] = useState(0)
  useEffect(() => {
    if (!enabled) return
    let timer = 0
    const next = () => {
      timer = window.setTimeout(() => {
        if (document.visibilityState === "visible") setBlinks((count) => count + 1)
        next()
      }, 3800 + Math.random() * 3200)
    }
    next()
    return () => window.clearTimeout(timer)
  }, [enabled])
  return blinks
}

export function HelperAvatar({
  mood = "idle",
  size = "md",
  still: alwaysStill = false,
  className,
}: {
  mood?: Mood
  size?: keyof typeof SIZES
  /** Never moves: for the small copies beside the guide's lines, so only the header one blinks. */
  still?: boolean
  className?: string
}) {
  const still = (useReducedMotion() ?? false) || alwaysStill
  const blinks = useBlink(!still && mood !== "success")
  const happy = mood === "wave" || mood === "success"
  const look = mood === "typing" && !still ? { x: 1.6, y: -1 } : { x: 0, y: 0 }
  const shade = `helper-shade-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`

  return (
    <span aria-hidden="true" className={cn("relative inline-flex shrink-0", SIZES[size], className)}>
      <AnimatePresence>
        {mood === "success" && !still && (
          <m.span
            key="ripple"
            className="absolute inset-0 rounded-[30%] bg-primary"
            initial={{ opacity: 0.3, scale: 1 }}
            animate={{ opacity: 0, scale: 1.65 }}
            transition={{ duration: 0.75, ease: EASE }}
          />
        )}
      </AnimatePresence>
      <m.svg
        viewBox="0 0 48 48"
        className="relative size-full overflow-visible"
        style={{ originX: 0.5, originY: 0.9 }}
        animate={
          still
            ? undefined
            : mood === "wave"
              ? { rotate: [0, -11, 8, -5, 2, 0], transition: { duration: 1.1, ease: "easeInOut" } }
              : mood === "success"
                ? { scale: [1, 1.09, 1], transition: { duration: 0.45, ease: EASE } }
                : { rotate: 0, scale: 1 }
        }
      >
        <defs>
          {/* The brand gradient, fresh green to the accent green. */}
          <linearGradient id={shade} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#16b26b" />
            <stop offset="1" stopColor="#0b8550" />
          </linearGradient>
        </defs>
        <path d={HEAD} fill={`url(#${shade})`} />
        <path d={HEAD} fill="none" className="stroke-white/15" strokeWidth="1" />
        {/* A new key per blink replays the blink from where the eyes already are. */}
        <m.g
          key={blinks}
          initial={{ scaleY: 1, ...look }}
          animate={still || happy ? { scaleY: 1, ...look } : { scaleY: blinks ? [1, 0.12, 1] : 1, ...look }}
          transition={{ duration: 0.18, ease: "easeInOut", x: { duration: 0.3, ease: EASE }, y: { duration: 0.3, ease: EASE } }}
          style={{ originX: 0.5, originY: 0.5 }}
          opacity={happy ? 0 : 1}
        >
          <rect x="15.2" y="15.5" width="4.6" height="9" rx="2.3" fill="#fff" />
          <rect x="28.2" y="15.5" width="4.6" height="9" rx="2.3" fill="#fff" />
        </m.g>
        <g opacity={happy ? 1 : 0} fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round">
          <path d="M14.8 21.6q2.7-3.6 5.4 0" />
          <path d="M27.8 21.6q2.7-3.6 5.4 0" />
        </g>
        <path d="M20 29.2q4 3.1 8 0" fill="none" stroke="#fff" strokeWidth="2.4" strokeLinecap="round" opacity={0.92} />
      </m.svg>
      <AnimatePresence>
        {mood === "success" && (
          <m.span
            key="check"
            className="absolute -right-1 -bottom-1 grid size-[45%] min-h-4 min-w-4 place-items-center rounded-full border-2 border-card bg-card text-primary shadow-xs"
            initial={still ? { opacity: 0 } : { scale: 0.4, opacity: 0 }}
            animate={still ? { opacity: 1 } : { scale: 1, opacity: 1 }}
            transition={still ? { duration: 0 } : { delay: 0.15, type: "spring", stiffness: 420, damping: 22 }}
          >
            <CheckIcon weight="bold" className="size-[70%]" />
          </m.span>
        )}
      </AnimatePresence>
    </span>
  )
}
