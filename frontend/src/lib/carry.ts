// Changing the page language reloads the page. What the customer typed is carried across in this tab only, in the
// same format app/static/customer.js uses ("deskline-typed": the form's target path and its values), so either
// script can pick it up on the next page.

const KEY = "deskline-typed"
let current: { target: string; values: Record<string, string> } | null = null

/** The form on screen reports what it holds, so a language switch can carry it. */
export function setCarry(target: string, values: Record<string, string>): void {
  current = { target, values }
}

export function saveCarry(): void {
  if (!current) return
  const values = Object.fromEntries(Object.entries(current.values).filter(([, value]) => value.trim()))
  if (!Object.keys(values).length) return
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ target: current.target, values }))
  } catch {
    // Storage is off: the page still changes language.
  }
}

/** What was carried here for this form, read once. Falls back to the server page's own fields, which
 * customer.js may already have filled, or which hold what a failed form post sent. */
export function takeCarry(target: string, fallback: HTMLElement | null): Record<string, string> {
  let values: Record<string, string> = {}
  try {
    const kept = JSON.parse(sessionStorage.getItem(KEY) ?? "null")
    if (kept && kept.target === target && kept.values && typeof kept.values === "object") {
      values = Object.fromEntries(Object.entries(kept.values).filter(([, value]) => typeof value === "string")) as Record<string, string>
      sessionStorage.removeItem(KEY)
    }
  } catch {
    // Nothing kept, or storage is off.
  }
  fallback?.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("form input[name], form textarea[name]").forEach((field) => {
    if (["email", "text", "textarea"].includes(field.type) && field.value && !values[field.name]) values[field.name] = field.value
  })
  return values
}
