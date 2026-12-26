// Light is the default. Dark applies only when this browser chose it: the staff workspace keeps that choice under
// "deskline-theme" (app/static/theme.js), and the customer pages follow the same choice.
const KEY = "deskline-theme"

function apply(): void {
  let dark = false
  try {
    dark = localStorage.getItem(KEY) === "dark"
  } catch {
    // Storage blocked: stay light.
  }
  if (dark) document.documentElement.dataset.theme = "dark"
  else delete document.documentElement.dataset.theme
}

export function followStoredTheme(): void {
  apply()
  window.addEventListener("storage", (event) => {
    if (event.key === KEY || event.key === null) apply()
  })
}
