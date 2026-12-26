// The page's starting state, written by the server into <script type="application/json" id="portal-data">
// (app/portal.py). It is data, never code.

export type Language = "en" | "hi" | "bn"
export type Status = "open" | "in_progress" | "waiting" | "resolved"

export interface Message {
  id: number
  author: "agent" | "customer"
  body: string
  created_at: string
  lang: string
}

export interface TicketSummary {
  reference: string
  subject: string
  status: Status
  created_at: string
  subject_lang: string
  updated_at?: string
}

interface Base {
  lang: Language
  copy: Record<string, string>
  mail: boolean
  staff: boolean
  error: string | null
  error_field: string | null
}

export interface IntakeData extends Base {
  view: "intake"
  chosen_language: string
  fields: { email: string; subject: string; body: string }
}

export interface TicketData extends Base {
  view: "ticket"
  ticket: TicketSummary
  messages: Message[]
  token: string
  action_id: string
  body: string
}

export interface MyTicketData extends Base {
  view: "my-ticket"
  email: string
  csrf: string
  ticket: TicketSummary
  messages: Message[]
  action_id: string
  body: string
}

export interface MyEmailData extends Base {
  view: "my-email"
  email: string
}

export interface MySentData extends Base {
  view: "my-sent"
}

export interface MyOpenData extends Base {
  view: "my-open"
  token: string
  confirm: string
}

export interface MyListData extends Base {
  view: "my-list"
  email: string
  csrf: string
  tickets: TicketSummary[]
}

export interface ErrorData extends Base {
  view: "error"
}

export type PortalData = IntakeData | TicketData | MyTicketData | MyEmailData | MySentData | MyOpenData | MyListData | ErrorData

const VIEWS = new Set(["intake", "ticket", "my-ticket", "my-email", "my-sent", "my-open", "my-list", "error"])

export function readPortalData(): PortalData | null {
  const element = document.getElementById("portal-data")
  if (!element?.textContent) return null
  try {
    const data = JSON.parse(element.textContent) as PortalData
    if (!data || typeof data !== "object" || !VIEWS.has(data.view) || typeof data.copy !== "object") return null
    return data
  } catch {
    return null
  }
}
