// Switching from the server's page to the portal, and back if the portal fails.
//
// The server's page (#portal-fallback) is complete on its own and styled by main.css. The portal's stylesheet
// arrives switched off (media="not all") so it never touches that page. When the portal starts, it turns its own
// stylesheet on, turns main.css off and takes the server's page out. If the portal breaks, restoreFallback()
// puts everything back, and the customer carries on with the server's page.

let fallback: HTMLElement | null = null
let fallbackParent: Node | null = null
let fallbackNext: Node | null = null

const portalSheets = () => [...document.querySelectorAll<HTMLLinkElement>("link[data-portal-css]")]
const fallbackSheets = () => [...document.querySelectorAll<HTMLLinkElement>("link[data-fallback-css]")]

/** Calls ready() once the portal's stylesheets have loaded: at once when they already have. */
export function whenStylesReady(ready: () => void): void {
  const pending = portalSheets().filter((link) => !link.sheet)
  if (!pending.length) {
    ready()
    return
  }
  let left = pending.length
  const done = () => {
    left -= 1
    if (left === 0) ready()
  }
  pending.forEach((link) => {
    link.addEventListener("load", done, { once: true })
    link.addEventListener("error", done, { once: true })
  })
}

export function takeOver(): HTMLElement | null {
  portalSheets().forEach((link) => (link.media = "all"))
  fallbackSheets().forEach((link) => (link.disabled = true))
  fallback = document.getElementById("portal-fallback")
  if (fallback) {
    fallbackParent = fallback.parentNode
    fallbackNext = fallback.nextSibling
    fallback.remove()
  }
  return fallback
}

export function restoreFallback(): void {
  fallbackSheets().forEach((link) => (link.disabled = false))
  portalSheets().forEach((link) => (link.media = "not all"))
  if (fallback && fallbackParent && !fallback.isConnected) {
    fallbackParent.insertBefore(fallback, fallbackNext && fallbackNext.parentNode === fallbackParent ? fallbackNext : null)
    fallback.removeAttribute("data-portal-fallback")
  }
  const root = document.getElementById("portal-root")
  if (root) root.hidden = true
}

export const fallbackElement = () => fallback
