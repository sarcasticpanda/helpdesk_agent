import { useEffect, useRef } from "react"

/** Runs refresh() every few seconds while the page is visible, and at once when the customer comes back to it. */
export function usePolling(refresh: () => void, everyMs: number, enabled = true): void {
  const latest = useRef(refresh)
  latest.current = refresh
  useEffect(() => {
    if (!enabled) return
    const tick = () => {
      if (document.visibilityState === "visible") latest.current()
    }
    const timer = window.setInterval(tick, everyMs)
    const onVisible = () => {
      if (document.visibilityState === "visible") latest.current()
    }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [everyMs, enabled])
}
