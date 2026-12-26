// Tickets on this device: the private ticket pages this browser opened, newest first, at most 10. The same list
// and format as app/static/customer.js (localStorage "deskline-tickets"), so both scripts share it. Nothing about
// it is sent to the server.

export interface DeviceTicket {
  reference: string
  subject: string
  path: string
  at?: string
}

const KEY = "deskline-tickets"
const LIMIT = 10
const PRIVATE_PATH = /^\/customer\/[A-Za-z0-9_-]{20,100}$/

export function deviceTickets(): DeviceTicket[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? "null")
    if (!Array.isArray(kept)) return []
    return kept
      .filter((item): item is DeviceTicket => !!item && typeof item.reference === "string" && typeof item.subject === "string"
        && typeof item.path === "string" && PRIVATE_PATH.test(item.path))
      .slice(0, LIMIT)
  } catch {
    return []
  }
}

export function rememberTicket(reference: string, subject: string, path: string): void {
  if (!PRIVATE_PATH.test(path)) return
  const entry: DeviceTicket = { reference, subject, path, at: new Date().toISOString() }
  const latest = [entry, ...deviceTickets().filter((item) => item.reference !== reference)].slice(0, LIMIT)
  try {
    localStorage.setItem(KEY, JSON.stringify(latest))
  } catch {
    // Storage is off: the page works the same.
  }
}

export function forgetTickets(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    // Storage is off, so nothing was kept.
  }
}
