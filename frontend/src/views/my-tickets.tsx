import { useEffect, useRef, useState, type ReactNode } from "react"
import {
  ArrowLeftIcon, CaretRightIcon, EnvelopeOpenIcon, EnvelopeSimpleIcon, KeyIcon, PlusIcon, SignOutIcon, TicketIcon, WarningCircleIcon,
} from "@phosphor-icons/react"

import { SiteShell } from "@/components/site-shell"
import { StatusBadge } from "@/components/status-badge"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty"
import { Field, FieldError, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { api } from "@/lib/api"
import { fallbackElement } from "@/lib/boot"
import { setCarry, takeCarry } from "@/lib/carry"
import type { MyEmailData, MyListData, MyOpenData, MySentData } from "@/lib/data"
import { useI18n } from "@/lib/i18n"
import { formatDateTime, relative } from "@/lib/time"

// My tickets: ask for a sign-in link by email, the "check your email" page, the one-button sign-in page, and the
// list of tickets from that address. The email form always answers the same way, whether or not the address has
// tickets, so nobody can learn which addresses do.

function Card({ icon, title, children, labelledBy = "card-title" }: { icon: ReactNode; title: string; children: ReactNode; labelledBy?: string }) {
  return (
    <section aria-labelledby={labelledBy} className="rounded-lg border border-border bg-card p-5 shadow-panel sm:p-8">
      <span aria-hidden="true" className="mb-5 grid size-11 place-items-center rounded-lg bg-accent text-accent-foreground">
        {icon}
      </span>
      <h1 id={labelledBy} className="text-[1.625rem] leading-tight font-semibold tracking-[-0.02em]">
        {title}
      </h1>
      {children}
    </section>
  )
}

export function MyEmailView({ data }: { data: MyEmailData }) {
  const { lang, t } = useI18n()
  const [email, setEmail] = useState(() => data.email || takeCarry("/my-tickets", fallbackElement()).email || "")
  const [error, setError] = useState<string | null>(data.error)
  const [busy, setBusy] = useState(false)
  const field = useRef<HTMLInputElement>(null)
  const inFlight = useRef(false)
  const signInProblem = !!data.error && data.error_field !== "email"

  useEffect(() => setCarry("/my-tickets", { email }), [email])
  useEffect(() => {
    if (data.error && data.error_field === "email") field.current?.focus()
  }, [data.error, data.error_field])

  const send = async () => {
    if (inFlight.current) return
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim()) || email.trim().length > 254) {
      setError(t("error_email"))
      field.current?.focus()
      return
    }
    inFlight.current = true
    setBusy(true)
    setError(null)
    const result = await api<{ next: string }>("/portal-api/my-tickets/link", {
      method: "POST",
      lang,
      body: { email: email.trim(), ui_language: lang },
      fallbackError: t("error_server"),
      networkError: t("error_network"),
    })
    inFlight.current = false
    if (result.ok) {
      window.location.assign(result.data.next)
      return
    }
    setBusy(false)
    setError(result.error)
    field.current?.focus()
  }

  return (
    <SiteShell place="my-tickets" width="narrow">
      <Card icon={<TicketIcon weight="bold" className="size-5" />} title={t("my_title")}>
        <p className="mt-2 leading-relaxed text-muted-foreground">{t("my_intro")}</p>
        {signInProblem && (
          <Alert variant="destructive" className="mt-5" role="alert">
            <WarningCircleIcon aria-hidden="true" weight="fill" />
            <AlertDescription>{data.error}</AlertDescription>
          </Alert>
        )}
        <form
          noValidate
          className="mt-6 flex flex-col gap-4"
          onSubmit={(event) => {
            event.preventDefault()
            send()
          }}
        >
          <Field data-invalid={error && !signInProblem ? true : undefined} className="gap-1.5">
            <FieldLabel htmlFor="my-email" className="text-sm font-medium">
              {t("email")}
            </FieldLabel>
            <Input
              ref={field}
              id="my-email"
              name="email"
              type="email"
              autoComplete="email"
              inputMode="email"
              spellCheck={false}
              autoCapitalize="none"
              maxLength={254}
              value={email}
              aria-invalid={error && !signInProblem ? true : undefined}
              aria-describedby={error && !signInProblem ? "my-email-error" : undefined}
              onChange={(event) => {
                setEmail(event.target.value)
                if (error && !signInProblem) setError(null)
              }}
            />
            {error && !signInProblem && <FieldError id="my-email-error" className="font-medium">{error}</FieldError>}
          </Field>
          <Button type="submit" aria-disabled={busy || undefined} className="w-full">
            {busy ? <Spinner /> : <EnvelopeSimpleIcon aria-hidden="true" weight="bold" />}
            {busy ? t("sending") : t("my_send")}
          </Button>
        </form>
      </Card>
      <p className="mt-6 text-center text-sm">
        <a href={`/?lang=${lang}`} className="inline-flex min-h-11 items-center font-medium text-link underline-offset-4 hover:underline">
          {t("my_new_ticket")}
        </a>
      </p>
    </SiteShell>
  )
}

export function MySentView(_: { data: MySentData }) {
  const { lang, t } = useI18n()
  return (
    <SiteShell place="my-tickets" width="narrow">
      <Card icon={<EnvelopeOpenIcon weight="bold" className="size-5" />} title={t("my_sent_title")} labelledBy="sent-title">
        <p role="status" className="mt-3 text-[1.0625rem] leading-relaxed">
          {t("my_sent")}
        </p>
        <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{t("my_sent_help")}</p>
        <Button asChild variant="outline" className="mt-6 w-full sm:w-auto">
          <a href={`/my-tickets?lang=${lang}`}>
            <ArrowLeftIcon aria-hidden="true" />
            {t("my_again")}
          </a>
        </Button>
      </Card>
    </SiteShell>
  )
}

export function MyOpenView({ data }: { data: MyOpenData }) {
  const { lang, t } = useI18n()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inFlight = useRef(false)

  const open = async () => {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setError(null)
    const result = await api<{ next: string }>(`/my-tickets/open/${data.token}/confirm`, {
      method: "POST",
      lang,
      body: { confirm: data.confirm, ui_language: lang },
      fallbackError: t("error_server"),
      networkError: t("error_network"),
    })
    if (result.ok) {
      window.location.assign(result.data.next)
      return
    }
    inFlight.current = false
    setBusy(false)
    setError(result.error)
  }

  return (
    <SiteShell place="my-tickets" width="narrow">
      <Card icon={<KeyIcon weight="bold" className="size-5" />} title={t("my_open_title")} labelledBy="open-title">
        <p className="mt-2 leading-relaxed text-muted-foreground">{t("my_open_text")}</p>
        {error && (
          <Alert variant="destructive" className="mt-5" role="alert">
            <WarningCircleIcon aria-hidden="true" weight="fill" />
            <AlertDescription>
              <p>{error}</p>
              <a href={`/my-tickets?lang=${lang}`} className="font-medium text-link underline underline-offset-4">
                {t("my_send")}
              </a>
            </AlertDescription>
          </Alert>
        )}
        <Button type="button" onClick={open} aria-disabled={busy || undefined} className="mt-6 w-full">
          {busy ? <Spinner /> : <TicketIcon aria-hidden="true" weight="bold" />}
          {busy ? t("opening") : t("my_open_button")}
        </Button>
      </Card>
    </SiteShell>
  )
}

export function MyListView({ data }: { data: MyListData }) {
  const { lang, t } = useI18n()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const signOut = async () => {
    setBusy(true)
    const result = await api<{ next: string }>("/my-tickets/api/sign-out", {
      method: "POST",
      lang,
      body: { csrf: data.csrf, ui_language: lang },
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
    <SiteShell place="my-tickets">
      <div className="mx-auto flex max-w-3xl flex-col gap-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0">
            <h1 className="text-[1.75rem] leading-tight font-semibold tracking-[-0.02em] sm:text-[2rem]">{t("my_title")}</h1>
            <p className="mt-1.5 text-muted-foreground">
              {t("my_signed_in")} <span className="font-medium break-all text-foreground">{data.email}</span>
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <Button asChild className="flex-1 sm:flex-none">
              <a href={`/?lang=${lang}`}>
                <PlusIcon aria-hidden="true" weight="bold" />
                {t("my_new_ticket")}
              </a>
            </Button>
            <Button type="button" variant="outline" onClick={signOut} disabled={busy} className="flex-1 sm:flex-none">
              {busy ? <Spinner /> : <SignOutIcon aria-hidden="true" />}
              {t("my_sign_out")}
            </Button>
          </div>
        </div>
        {error && (
          <p role="alert" className="text-sm font-medium text-destructive">
            {error}
          </p>
        )}
        {data.tickets.length ? (
          <section aria-labelledby="list-title" className="flex flex-col gap-3">
            <h2 id="list-title" className="sr-only">
              {t("my_title")}
            </h2>
            <p className="text-sm text-muted-foreground">{t("my_list_intro")}</p>
            <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-card shadow-sm">
              {data.tickets.map((ticket) => {
                const updated = ticket.updated_at || ticket.created_at
                return (
                  <li key={ticket.reference}>
                    <a
                      href={`/my-tickets/${encodeURIComponent(ticket.reference)}?lang=${lang}`}
                      className="group flex min-h-16 items-center gap-4 px-4 py-3.5 transition-colors duration-150 hover:bg-muted/60 sm:px-5"
                    >
                      <div className="flex min-w-0 flex-1 flex-col gap-1.5 sm:flex-row sm:items-center sm:gap-4">
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium" dir="auto" lang={ticket.subject_lang || undefined}>
                            {ticket.subject}
                          </p>
                          <p className="mt-0.5 flex flex-wrap gap-x-4 gap-y-0.5 text-[0.8125rem] text-muted-foreground">
                            <span className="font-mono tabular">{ticket.reference}</span>
                            <span>
                              {t("my_last_update")}:{" "}
                              <time dateTime={updated} title={formatDateTime(updated, lang)}>
                                {relative(updated, lang)}
                              </time>
                            </span>
                          </p>
                        </div>
                        <StatusBadge status={ticket.status} />
                      </div>
                      <CaretRightIcon aria-hidden="true" className="size-4 shrink-0 text-muted-foreground transition-transform duration-150 group-hover:translate-x-0.5" />
                    </a>
                  </li>
                )
              })}
            </ul>
          </section>
        ) : (
          <Empty className="border border-dashed border-border-strong bg-card">
            <EmptyHeader>
              <EmptyMedia variant="icon" className="bg-accent text-accent-foreground">
                <TicketIcon aria-hidden="true" weight="bold" />
              </EmptyMedia>
              <EmptyTitle>
                <h2 className="text-lg font-semibold">{t("my_empty")}</h2>
              </EmptyTitle>
              <EmptyDescription>{t("description")}</EmptyDescription>
            </EmptyHeader>
            <EmptyContent>
              <Button asChild>
                <a href={`/?lang=${lang}`}>{t("my_new_ticket")}</a>
              </Button>
            </EmptyContent>
          </Empty>
        )}
      </div>
    </SiteShell>
  )
}
