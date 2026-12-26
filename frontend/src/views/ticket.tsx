import { useEffect, useRef, useState } from "react"
import { ArrowLeftIcon, ChatCircleDotsIcon, CheckCircleIcon, SignOutIcon, UserCircleIcon, WarningCircleIcon } from "@phosphor-icons/react"

import { Composer } from "@/components/composer"
import { PrivateLinkCard } from "@/components/copy-link"
import { HelperAvatar } from "@/components/helper-avatar"
import { SiteShell } from "@/components/site-shell"
import { StatusBadge } from "@/components/status-badge"
import { Thread } from "@/components/thread"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { usePolling } from "@/hooks/use-polling"
import { api } from "@/lib/api"
import { fallbackElement } from "@/lib/boot"
import { setCarry, takeCarry } from "@/lib/carry"
import type { Message, MyTicketData, TicketData, TicketSummary } from "@/lib/data"
import { rememberTicket } from "@/lib/device"
import { useI18n } from "@/lib/i18n"
import { randomId } from "@/lib/ids"
import { formatDateTime } from "@/lib/time"

interface Conversation {
  ticket: TicketSummary
  messages: Message[]
}

const MAX_MESSAGE = 6000
const REFRESH_MS = 15_000

// The private ticket page (/customer/{token}) and a My tickets ticket (/my-tickets/{reference}): the receipt or the
// signed-in strip, the status, the conversation and the reply box. A reply on a waiting or resolved ticket reopens
// it, as the server's form does. New replies from the team show up while the page is open.
export function TicketView({ data }: { data: TicketData | MyTicketData }) {
  const { lang, t } = useI18n()
  const signedIn = data.view === "my-ticket"
  const reference = data.ticket.reference
  const base = signedIn ? `/my-tickets/api/tickets/${encodeURIComponent(reference)}` : `/portal-api/customer/${data.token}`
  const target = signedIn ? `/my-tickets/${reference}` : `/customer/${data.token}`

  const [ticket, setTicket] = useState(data.ticket)
  const [messages, setMessages] = useState(data.messages)
  const [draft, setDraft] = useState(() => data.body || takeCarry(target, fallbackElement()).body || "")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(data.error)
  const [lost, setLost] = useState<string | null>(null)
  const [announcement, setAnnouncement] = useState("")
  const attempt = useRef<{ text: string; id: string }>({ text: "", id: data.action_id || randomId() })
  const field = useRef<HTMLTextAreaElement | HTMLInputElement | null>(null)

  useEffect(() => {
    if (!signedIn) rememberTicket(reference, data.ticket.subject, window.location.pathname)
  }, [signedIn, reference, data.ticket.subject])
  useEffect(() => setCarry(target, { body: draft }), [target, draft])
  useEffect(() => {
    if (data.error) field.current?.focus()
  }, [data.error])

  const apply = (next: Conversation, announce: boolean) => {
    const known = new Set(messages.map((message) => message.id))
    const arrived = next.messages.filter((message) => !known.has(message.id) && message.author === "agent")
    setTicket(next.ticket)
    setMessages(next.messages)
    if (announce && arrived.length) setAnnouncement(t("new_reply"))
  }

  usePolling(async () => {
    if (busy || lost) return
    const result = await api<Conversation>(base, { lang, fallbackError: t("error_server"), networkError: t("error_network") })
    if (result.ok) apply(result.data, true)
    else if (result.status === 401 || result.status === 404) setLost(signedIn && result.status === 401 ? t("session_ended") : result.error)
  }, REFRESH_MS, !lost)

  const send = async () => {
    const text = draft.trim()
    if (!text) {
      setError(t("error_message"))
      field.current?.focus()
      return
    }
    // The same text keeps its action id, so a retry after a lost answer never posts it twice.
    if (attempt.current.text !== draft) attempt.current = { text: draft, id: attempt.current.text ? randomId() : attempt.current.id }
    setBusy(true)
    setError(null)
    const result = await api<Conversation>(`${base}/messages`, {
      method: "POST",
      lang,
      body: { body: draft, action_id: attempt.current.id, ui_language: lang, ...(signedIn ? { csrf: data.csrf } : {}) },
      fallbackError: t("error_server"),
      networkError: t("send_failed"),
    })
    setBusy(false)
    if (result.ok) {
      apply(result.data, false)
      setDraft("")
      attempt.current = { text: "", id: randomId() }
      field.current?.focus()
      return
    }
    if (result.status === 401 && signedIn) setLost(t("session_ended"))
    else if (result.status === 404) setLost(result.error)
    setError(result.error)
    field.current?.focus()
  }

  const hasReply = messages.some((message) => message.author === "agent")
  const resolved = ticket.status === "resolved"

  return (
    <SiteShell place={signedIn ? "my-tickets" : "support"}>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_21rem] lg:grid-rows-[auto_1fr] lg:gap-x-10 lg:gap-y-6">
        <header className="flex min-w-0 flex-col gap-3 lg:col-start-1 lg:row-start-1">
          {signedIn && (
            <a href={`/my-tickets?lang=${lang}`} className="-ml-2 inline-flex min-h-11 w-fit items-center gap-1.5 rounded-md px-2 text-sm font-medium text-link hover:bg-muted sm:min-h-9">
              <ArrowLeftIcon aria-hidden="true" className="size-4" />
              {t("my_all")}
            </a>
          )}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-sm text-muted-foreground">
            <span>
              {t("reference")} <span className="font-mono font-medium text-foreground tabular">{ticket.reference}</span>
            </span>
            <StatusBadge status={ticket.status} />
          </div>
          <h1 className="text-[1.625rem] leading-tight font-semibold tracking-[-0.02em] wrap-break-word sm:text-[2rem]" dir="auto" lang={ticket.subject_lang || undefined}>
            {ticket.subject}
          </h1>
          <p className="text-sm text-muted-foreground">
            {t("opened")}{" "}
            <time dateTime={ticket.created_at} className="tabular">
              {formatDateTime(ticket.created_at, lang)}
            </time>
          </p>
        </header>

        <aside className="flex flex-col gap-4 lg:sticky lg:top-6 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start">
          {signedIn ? <SignedInCard email={data.email} csrf={data.csrf} /> : <PrivateLinkCard />}
        </aside>

        <div className="flex min-w-0 flex-col gap-4 lg:col-start-1 lg:row-start-2">
          {lost && (
            <Alert variant="destructive">
              <WarningCircleIcon aria-hidden="true" weight="fill" />
              <AlertDescription>
                <p>{lost}</p>
                {signedIn && (
                  <a href={`/my-tickets?lang=${lang}`} className="font-medium text-link underline underline-offset-4">
                    {t("my_send")}
                  </a>
                )}
              </AlertDescription>
            </Alert>
          )}
          {resolved ? (
            <Alert variant="success">
              <CheckCircleIcon aria-hidden="true" weight="fill" />
              <AlertDescription>{t("resolved_note")}</AlertDescription>
            </Alert>
          ) : ticket.status === "waiting" ? (
            <Alert variant="warning">
              <ChatCircleDotsIcon aria-hidden="true" weight="fill" />
              <AlertDescription>{t("waiting_note")}</AlertDescription>
            </Alert>
          ) : !hasReply ? (
            <div className="flex items-center gap-3 rounded-lg border border-accent-line bg-accent px-4 py-3">
              <HelperAvatar size="sm" />
              <p className="text-[0.9375rem] leading-relaxed">{t("received")}</p>
            </div>
          ) : null}

          <section aria-labelledby="conversation-title" className="overflow-hidden rounded-lg border border-border bg-card shadow-sm">
            <h2 id="conversation-title" className="border-b border-border px-4 py-3 text-sm font-semibold sm:px-6">
              {t("conversation")}
            </h2>
            <div className="px-4 py-5 sm:px-6 sm:py-6">
              <Thread messages={messages} />
            </div>
            <div className="border-t border-border bg-sunken px-4 pt-4 pb-2 sm:px-6">
              <Composer
                id="reply"
                label={t("followup")}
                value={draft}
                onChange={(value) => {
                  setDraft(value)
                  if (error) setError(null)
                }}
                onSubmit={send}
                busy={busy}
                disabled={!!lost}
                submitLabel={resolved ? t("reopen_send") : t("send")}
                busyLabel={t("sending")}
                maxLength={MAX_MESSAGE}
                error={error}
                fieldRef={field}
              />
            </div>
          </section>
          <p role="status" aria-live="polite" className="sr-only">
            {announcement}
          </p>
        </div>
      </div>
    </SiteShell>
  )
}

function SignedInCard({ email, csrf }: { email: string; csrf: string }) {
  const { lang, t } = useI18n()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const signOut = async () => {
    setBusy(true)
    const result = await api<{ next: string }>("/my-tickets/api/sign-out", {
      method: "POST",
      lang,
      body: { csrf, ui_language: lang },
      fallbackError: t("error_server"),
      networkError: t("error_network"),
    })
    if (result.ok) {
      window.location.assign(result.data.next)
      return
    }
    setBusy(false)
    setError(result.error)
  }
  return (
    <section className="rounded-lg border border-border bg-card p-4 shadow-sm sm:p-5" aria-label={t("my_title")}>
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-md bg-muted text-muted-foreground">
          <UserCircleIcon weight="bold" className="size-[1.125rem]" />
        </span>
        <div className="min-w-0">
          <p className="text-sm text-muted-foreground">{t("my_signed_in")}</p>
          <p className="truncate font-medium" title={email}>
            {email}
          </p>
        </div>
      </div>
      <Button type="button" variant="outline" className="mt-4 w-full" onClick={signOut} disabled={busy}>
        {busy ? <Spinner /> : <SignOutIcon aria-hidden="true" />}
        {t("my_sign_out")}
      </Button>
      {error && (
        <p role="alert" className="mt-2 text-sm font-medium text-destructive">
          {error}
        </p>
      )}
    </section>
  )
}
