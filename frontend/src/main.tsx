import "./index.css"

import { StrictMode } from "react"
import { flushSync } from "react-dom"
import { createRoot } from "react-dom/client"

import { App, loadView } from "@/app"
import { restoreFallback, takeOver, whenStylesReady } from "@/lib/boot"
import { readPortalData } from "@/lib/data"
import { followStoredTheme } from "@/lib/theme"

followStoredTheme()
const data = readPortalData()
const mount = document.getElementById("portal-root")

if (data && mount) {
  const styles = new Promise<void>((resolve) => whenStylesReady(resolve))
  Promise.all([loadView(data.view), styles])
    .then(([View]) => {
      takeOver()
      const root = createRoot(mount, {
        // A crash puts the server's page back, which works on its own.
        onUncaughtError: () => {
          queueMicrotask(() => {
            root.unmount()
            restoreFallback()
          })
        },
      })
      // Rendered at once, so the page never shows half of each.
      flushSync(() =>
        root.render(
          <StrictMode>
            <App data={data} View={View} />
          </StrictMode>
        )
      )
    })
    .catch(() => restoreFallback())
}
