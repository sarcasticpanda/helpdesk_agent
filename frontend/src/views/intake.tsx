import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { AnimatePresence, m, useReducedMotion } from "motion/react"
import { ArrowCounterClockwiseIcon, ChatsCircleIcon, RowsIcon } from "@phosphor-icons/react"

import { Composer } from "@/components/composer"
import { HelperAvatar, type Mood } from "@/components/helper-avatar"
import { SiteShell } from "@/components/site-shell"
import { TypingIndicator } from "@/components/typing-indicator"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Button } from "@/components/ui/button"
import { Message, MessageAvatar, MessageContent } from "@/components/ui/message"
import { api } from "@/lib/api"
import { fallbackElement } from "@/lib/boot"
import { setCarry, takeCarry } from "@/lib/carry"
import type { IntakeData } from "@/lib/data"
import { useI18n } from "@/lib/i18n"
import { randomId } from "@/lib/ids"
import { cn } from "@/lib/utils"
import {
  checkField, DeviceTickets, Intro, LIMITS, MyTicketsLink, NextSteps, RequestFields, Stepper, suggestSubject,
  type Errors, type FieldName, type Values,
} from "@/views/intake-parts"

// The support page (/). A guided chat asks for the problem, a subject and an email address, one at a time, then
// shows all three to check and send. The plain form has the same three fields on one screen; the choice is kept
// in this browser. Both send exactly what the server's form sends and show its errors next to the field.

type Mode = "guided" | "form"
type Step = "body" | "subject" | "email" | "review"
interface Entry {
  id: string
  from: "guide" | "customer"
  text: string
  note?: boolean
}

const MODE_KEY = "deskline-intake-mode"
const ORDER: Step[] = ["body", "subject", "email", "review"]
const ASK: Record<Exclude<Step, "review">, string> = { body: "guide_ask_body", subject: "guide_ask_subject", email: "guide_ask_email" }

function savedMode(): Mode {
  try {
    return localStorage.getItem(MODE_KEY) === "form" ? "form" : "guided"
  } catch {
    return "guided"
  }
}

export function IntakeView({ data }: { data: IntakeData }) {
  const { lang, t } = useI18n()
  const still = useReducedMotion() ?? false

  // What the customer had already typed: from a language switch, or from the server's form after an error.
  const [start] = useState(() => {
    const carried = takeCarry("/tickets", fallbackElement())
    return {
      email: data.fields.email || carried.email || "",
      subject: data.fields.subject || carried.subject || "",
      body: data.fields.body || carried.body || "",
    }
  })
  const [mode, setMode] = useState<Mode>(() => (data.error ? "form" : savedMode()))
  const [values, setValues] = useState<Values>(start)
  const [errors, setErrors] = useState<Errors>(() => {
    if (!data.error) return {}
    const field = data.error_field as FieldName | null
    return field && ["email", "subject", "body"].includes(field) ? { [field]: data.error } : { form: data.error }
  })
  const [sending, setSending] = useState(false)
  const [done, setDone] = useState<{ reference: string; url: string } | null>(null)
  const inFlight = useRef(false)
  const request = useRef<{ fingerprint: string; id: string } | null>(null)

  useEffect(() => setCarry("/tickets", values), [values])

  const chooseMode = (next: Mode) => {
    setMode(next)
    try {
      localStorage.setItem(MODE_KEY, next)
    } catch {
      // Storage is off: the choice lasts for this page.
    }
  }

  const change = (name: FieldName, value: string) => {
    setValues((current) => ({ ...current, [name]: value }))
    if (errors[name] || errors.form) setErrors((current) => ({ ...current, [name]: undefined, form: undefined }))
  }

  /** Sends the ticket once. A double click or a second Enter while it is on its way does nothing. */
  const submit = async (): Promise<FieldName | "ok" | "error"> => {
    if (inFlight.current || done) return "error"
    const found: Errors = {}
    for (const name of ["email", "subject", "body"] as const) found[name] = checkField(name, values[name], t)
    const first = (["email", "subject", "body"] as const).find((name) => found[name])
    if (first) {
      setErrors(found)
      return first
    }
    const body = { email: values.email.trim(), subject: values.subject.trim(), body: values.body }
    const fingerprint = JSON.stringify(body)
    // A retry of the same content reuses its request id, so the server returns the first ticket instead of a copy.
    if (request.current?.fingerprint !== fingerprint) request.current = { fingerprint, id: randomId(24) }
    inFlight.current = true
    setSending(true)
    setErrors({})
    const result = await api<{ reference: string; url: string }>("/portal-api/tickets", {
      method: "POST",
      lang,
      body: { ...body, ui_language: data.chosen_language || "", request_id: request.current.id },
      fallbackError: t("error_server"),
      networkError: t("error_network"),
    })
    inFlight.current = false
    setSending(false)
    if (result.ok) {
      setDone(result.data)
      window.setTimeout(() => window.location.assign(result.data.url), still ? 1200 : 2000)
      return "ok"
    }
    const field = result.field as FieldName | null
    if (field && ["email", "subject", "body"].includes(field)) {
      setErrors({ [field]: result.error })
      return field
    }
    setErrors({ form: result.error })
    return "error"
  }

  const shared = { values, errors, change, submit, sending, done }

  return (
    <SiteShell place="support">
      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:grid-rows-[auto_auto_1fr] lg:gap-x-14 lg:gap-y-8">
        <div className="lg:col-start-1 lg:row-start-1 lg:pt-4">
          <Intro />
        </div>
        <div className="min-w-0 lg:col-start-2 lg:row-span-3 lg:row-start-1">
          {mode === "guided" ? (
            <GuidedIntake {...shared} start={start} onPlain={() => chooseMode("form")} />
          ) : (
            <PlainIntake {...shared} onGuided={() => chooseMode("guided")} focusFirst={!!data.error} />
          )}
        </div>
        <div className="flex flex-col gap-6 lg:col-start-1 lg:row-start-2">
          <MyTicketsLink />
          <DeviceTickets />
        </div>
        <div className="lg:col-start-1 lg:row-start-3">
          <NextSteps />
        </div>
      </div>
    </SiteShell>
  )
}

interface Shared {
  values: Values
  errors: Errors
  change: (name: FieldName, value: string) => void
  submit: () => Promise<FieldName | "ok" | "error">
  sending: boolean
  done: { reference: string; url: string } | null
}

function focusField(prefix: string, name: FieldName) {
  window.setTimeout(() => document.getElementById(`${prefix}-${name}`)?.focus(), 0)
}

function PlainIntake({ values, errors, change, submit, sending, done, onGuided, focusFirst }: Shared & { onGuided: () => void; focusFirst: boolean }) {
  const { t } = useI18n()
  useEffect(() => {
    if (!focusFirst) return
    const first = (["email", "subject", "body"] as const).find((name) => errors[name])
    if (first) focusField("plain", first)
    // Only for the error the server's page arrived with.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return (
    <section aria-labelledby="plain-title" className="overflow-hidden rounded-lg border border-border bg-card shadow-panel">
      <header className="flex items-center gap-3 border-b border-border px-4 py-3 sm:px-5">
        <h2 id="plain-title" className="flex-1 text-lg font-semibold">
          {t("form")}
        </h2>
        <Button type="button" variant="ghost" size="sm" onClick={onGuided}>
          <ChatsCircleIcon aria-hidden="true" />
          {t("form_guided")}
        </Button>
      </header>
      <div className="p-4 sm:p-6">
        {done ? (
          <Success reference={done.reference} url={done.url} />
        ) : (
          <RequestFields
            idPrefix="plain"
            values={values}
            errors={errors}
            onChange={change}
            sending={sending}
            onSubmit={async () => {
              const outcome = await submit()
              if (outcome !== "ok" && outcome !== "error") focusField("plain", outcome)
            }}
          />
        )}
      </div>
    </section>
  )
}

function Success({ reference, url }: { reference: string; url: string }) {
  const { t } = useI18n()
  return (
    <div className="flex flex-col items-center gap-4 py-8 text-center" role="status">
      <HelperAvatar mood="success" size="lg" />
      <p className="max-w-[36ch] text-[1.0625rem] leading-relaxed">{t("guide_done", { reference })}</p>
      <Button asChild variant="outline">
        <a href={url}>{t("guide_open")}</a>
      </Button>
    </div>
  )
}

/** The conversation so far, rebuilt from answers already given (after a language switch nothing is asked twice). */
function replay(start: Values, t: (key: string) => string): { entries: Entry[]; step: Step } {
  const entries: Entry[] = [
    { id: "hello", from: "guide", text: t("guide_hello") },
    { id: "ask-body", from: "guide", text: t("guide_ask_body") },
  ]
  let step: Step = "body"
  for (const name of ["body", "subject", "email"] as const) {
    if (step !== name || checkField(name, start[name], t)) break
    entries.push({ id: `answer-${name}`, from: "customer", text: start[name].trim() })
    step = ORDER[ORDER.indexOf(step) + 1]
    entries.push(
      step === "review"
        ? { id: "review", from: "guide", text: t("guide_review") }
        : { id: `ask-${step}`, from: "guide", text: t(ASK[step as Exclude<Step, "review">]) }
    )
  }
  return { entries, step }
}

function GuidedIntake({ values, errors, change, submit, sending, done, start, onPlain }: Shared & { start: Values; onPlain: () => void }) {
  const { t } = useI18n()
  const still = useReducedMotion() ?? false
  const resumed = !!start.body.trim()
  const [{ entries, step }, setChat] = useState(() => (resumed ? replay(start, t) : { entries: [] as Entry[], step: "body" as Step }))
  const [typing, setTyping] = useState(false)
  const [mood, setMood] = useState<Mood>("idle")
  const [draft, setDraft] = useState(() => (step === "review" ? "" : values[step]))
  const [stepError, setStepError] = useState<string | null>(null)
  const log = useRef<HTMLDivElement>(null)
  const field = useRef<HTMLTextAreaElement | HTMLInputElement | null>(null)
  const sendButton = useRef<HTMLButtonElement>(null)
  const timers = useRef<number[]>([])
  const [finePointer] = useState(() => window.matchMedia("(pointer: fine)").matches)

  const later = (run: () => void, ms: number) => {
    timers.current.push(window.setTimeout(run, still ? 0 : ms))
  }
  useEffect(() => () => timers.current.forEach((timer) => window.clearTimeout(timer)), [])

  /** The guide "writes" for a moment, then says its lines. */
  const guideSays = (lines: Entry[], after?: () => void) => {
    if (still) {
      setChat((chat) => ({ ...chat, entries: [...chat.entries, ...lines] }))
      after?.()
      return
    }
    setTyping(true)
    setMood("typing")
    later(() => {
      setTyping(false)
      setMood("idle")
      setChat((chat) => ({ ...chat, entries: [...chat.entries, ...lines] }))
      after?.()
    }, 650 + Math.min(lines.reduce((sum, line) => sum + line.text.length, 0) * 4, 450))
  }

  // The greeting: a short wave, once.
  useEffect(() => {
    if (resumed) return
    later(() => {
      guideSays(
        [
          { id: "hello", from: "guide", text: t("guide_hello") },
          { id: "ask-body", from: "guide", text: t("guide_ask_body") },
        ],
        () => {
          if (!still) {
            setMood("wave")
            later(() => setMood((current) => (current === "wave" ? "idle" : current)), 1200)
          }
        }
      )
    }, 250)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (done) setMood("success")
  }, [done])

  // Keep the newest line in view. On the review step that is the card, down to its send button.
  useLayoutEffect(() => {
    const box = log.current
    if (!box) return
    box.scrollTo({ top: box.scrollHeight, behavior: still ? "auto" : "smooth" })
  }, [entries.length, typing, step, still, done])

  const waitingForGuide = typing || (step !== "review" && entries[entries.length - 1]?.from === "customer")

  const answer = () => {
    if (step === "review" || waitingForGuide) return
    const problem = checkField(step, draft, t)
    if (problem) {
      setStepError(problem)
      field.current?.focus()
      return
    }
    setStepError(null)
    const text = step === "body" ? draft : draft.trim()
    change(step, text)
    const next = ORDER[ORDER.indexOf(step) + 1]
    setChat((chat) => ({ entries: [...chat.entries, { id: `answer-${step}-${chat.entries.length}`, from: "customer", text: text.trim() }], step: chat.step }))
    if (next === "review") {
      guideSays([{ id: "review", from: "guide", text: t("guide_review") }], () => {
        setChat((chat) => ({ ...chat, step: "review" }))
        window.setTimeout(() => sendButton.current?.focus({ preventScroll: true }), 50)
      })
      setDraft("")
      return
    }
    const suggestion = next === "subject" && !values.subject.trim() ? suggestSubject(text) : ""
    const lines: Entry[] = [{ id: `ask-${next}`, from: "guide", text: t(ASK[next as Exclude<Step, "review">]) }]
    if (suggestion) lines.push({ id: "suggested", from: "guide", text: t("guide_subject_suggested"), note: true })
    setDraft("")
    guideSays(lines, () => {
      setChat((chat) => ({ ...chat, step: next }))
      // Something typed while the guide was writing stays; otherwise the earlier answer or the suggestion fills in.
      setDraft((typed) => typed || (next === "subject" ? values.subject || suggestion : values[next as FieldName]))
      window.setTimeout(() => {
        field.current?.focus()
        if (suggestion && field.current instanceof HTMLInputElement) field.current.select()
      }, 30)
    })
  }

  const restart = () => {
    timers.current.forEach((timer) => window.clearTimeout(timer))
    timers.current = []
    setTyping(false)
    setStepError(null)
    for (const name of ["email", "subject", "body"] as const) change(name, "")
    setChat({ entries: [{ id: "hello", from: "guide", text: t("guide_hello") }, { id: "ask-body", from: "guide", text: t("guide_ask_body") }], step: "body" })
    setDraft("")
    setMood("idle")
    window.setTimeout(() => field.current?.focus(), 30)
  }

  const stepIndex = done || step === "review" ? 3 : ORDER.indexOf(step)
  const composer =
    step === "body"
      ? { label: t("message"), multiline: true, max: LIMITS.body, type: "text" as const }
      : step === "subject"
        ? { label: t("subject"), multiline: false, max: LIMITS.subject, type: "text" as const }
        : { label: t("email"), multiline: false, max: LIMITS.email, type: "email" as const }

  return (
    <section
      aria-labelledby="guide-title"
      className="flex h-[min(44rem,calc(100dvh-7rem))] min-h-[30rem] flex-col overflow-hidden rounded-lg border border-border bg-card shadow-panel"
    >
      <header className="flex items-center gap-3 border-b border-border px-4 py-3 sm:px-5">
        <HelperAvatar mood={mood} />
        <div className="min-w-0 flex-1">
          <h2 id="guide-title" className="leading-tight font-semibold">
            {t("guide_name")}
          </h2>
          <p className="text-[0.8125rem] leading-snug text-muted-foreground">{t("guide_role")}</p>
        </div>
        <Button type="button" variant="ghost" size="sm" onClick={onPlain} className="shrink-0">
          <RowsIcon aria-hidden="true" />
          <span className="max-sm:sr-only">{t("form_simple")}</span>
        </Button>
      </header>
      <Stepper step={stepIndex} />
      <div ref={log} className="relative flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-5">
        <div role="log" aria-live="polite" aria-label={t("guide_name")}>
          <ol className="flex flex-col gap-2.5">
            {entries.map((entry, index) => {
              const lastOfGroup = entries[index + 1]?.from !== entry.from
              const firstOfGroup = entries[index - 1]?.from !== entry.from
              const guide = entry.from === "guide"
              return (
                <m.li
                  key={entry.id}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.28, ease: [0.2, 0, 0, 1] }}
                  className={cn(firstOfGroup && index > 0 && "mt-2.5")}
                >
                  <Message align={guide ? "start" : "end"}>
                    {guide && (
                      <MessageAvatar className="mb-0 w-7">
                        {lastOfGroup && !(typing && index === entries.length - 1) ? <HelperAvatar size="sm" mood="idle" className="size-7" still /> : null}
                      </MessageAvatar>
                    )}
                    <MessageContent>
                      {guide ? <span className="sr-only">{t("guide_name")}: </span> : <span className="sr-only">{t("customer")}: </span>}
                      <Bubble variant={guide ? "muted" : "default"} align={guide ? "start" : "end"}>
                        <BubbleContent dir="auto" className={cn(entry.note && "bg-transparent! px-0 py-0 text-[0.8125rem] text-muted-foreground")}>
                          {entry.text}
                        </BubbleContent>
                      </Bubble>
                    </MessageContent>
                  </Message>
                </m.li>
              )
            })}
            {typing && (
              <li className="mt-2.5">
                <Message align="start">
                  <MessageAvatar className="mb-0 w-7">
                    <HelperAvatar size="sm" mood="idle" className="size-7" still />
                  </MessageAvatar>
                  <MessageContent>
                    <Bubble variant="muted" align="start">
                      <BubbleContent>
                        <TypingIndicator label={t("guide_typing")} />
                      </BubbleContent>
                    </Bubble>
                  </MessageContent>
                </Message>
              </li>
            )}
            {done && (
              <m.li initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.28, ease: [0.2, 0, 0, 1] }} className="mt-2.5">
                <Message align="start">
                  <MessageAvatar className="mb-0 w-7">
                    <HelperAvatar size="sm" mood="idle" className="size-7" still />
                  </MessageAvatar>
                  <MessageContent>
                    <Bubble variant="muted" align="start">
                      <BubbleContent>
                        <p>{t("guide_done", { reference: done.reference })}</p>
                        <a href={done.url} className="mt-1 inline-flex min-h-11 items-center font-medium text-link underline underline-offset-4 sm:min-h-0">
                          {t("guide_open")}
                        </a>
                      </BubbleContent>
                    </Bubble>
                  </MessageContent>
                </Message>
              </m.li>
            )}
          </ol>
        </div>
        <AnimatePresence>
          {step === "review" && !done && (
            <m.div
              key="review"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.3, ease: [0.2, 0, 0, 1] }}
              className="mt-4 rounded-lg border border-border bg-card p-4 shadow-sm sm:ml-9 sm:p-5"
            >
              <RequestFields
                idPrefix="review"
                compact
                values={values}
                errors={errors}
                onChange={change}
                sending={sending}
                firstFieldRef={sendButton}
                onSubmit={async () => {
                  const outcome = await submit()
                  if (outcome !== "ok" && outcome !== "error") focusField("review", outcome)
                }}
              />
            </m.div>
          )}
        </AnimatePresence>
      </div>
      {step !== "review" && !done && (
        <div className="border-t border-border bg-card px-3 pt-3 pb-1 sm:px-4">
          <Composer
            key={step}
            id={`guided-${step}`}
            label={composer.label}
            labelHidden
            value={draft}
            onChange={(value) => {
              setDraft(value)
              if (stepError) setStepError(null)
            }}
            onSubmit={answer}
            submitLabel={t("guide_next")}
            iconOnly
            enterSends
            multiline={composer.multiline}
            type={composer.type}
            inputMode={composer.type === "email" ? "email" : "text"}
            autoComplete={composer.type === "email" ? "email" : "off"}
            maxLength={composer.max}
            hint={step === "body" && finePointer ? t("guide_send_hint") : undefined}
            error={stepError}
            fieldRef={field}
          />
        </div>
      )}
      {(step === "review" || done) && (
        <div className="flex items-center justify-between gap-3 border-t border-border px-4 py-2 sm:px-5">
          <Button type="button" variant="ghost" size="sm" onClick={restart} disabled={sending || !!done}>
            <ArrowCounterClockwiseIcon aria-hidden="true" />
            {t("guide_restart")}
          </Button>
        </div>
      )}
    </section>
  )
}
