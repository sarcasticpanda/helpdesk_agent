import { useRef, useState, type Ref } from "react"
import { CaretRightIcon, CheckIcon, ChatsCircleIcon, LinkSimpleIcon, LockKeyIcon, PaperPlaneTiltIcon, TicketIcon, TranslateIcon } from "@phosphor-icons/react"

import { Button } from "@/components/ui/button"
import { Field, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { deviceTickets, forgetTickets } from "@/lib/device"
import { useI18n } from "@/lib/i18n"
import { cn } from "@/lib/utils"

export type FieldName = "email" | "subject" | "body"
export type Values = Record<FieldName, string>
export type Errors = Partial<Record<FieldName | "form", string>>

export const LIMITS = { email: 254, subject: 160, body: 6000 }
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** The checks the server makes (app/intake.py), so most mistakes show before anything is sent. */
export function checkField(name: FieldName, value: string, t: (key: string) => string): string | undefined {
  const text = value.trim()
  if (name === "email") return text.length <= LIMITS.email && EMAIL.test(text) ? undefined : t("error_email")
  if (name === "subject") return text.length >= 1 && text.length <= LIMITS.subject ? undefined : t("error_subject")
  return text.length >= 1 && value.length <= LIMITS.body ? undefined : t("error_message")
}

/** A first subject from the message: its first line, cut at a word near 60 characters. */
export function suggestSubject(body: string): string {
  const line = body.trim().split(/\r?\n/)[0].trim().replace(/\s+/g, " ")
  const sentence = line.split(/(?<=[.!?।])\s/)[0]
  if (sentence.length <= 64) return sentence.replace(/[.।]$/, "")
  const cut = sentence.slice(0, 60)
  const space = cut.lastIndexOf(" ")
  return `${(space > 30 ? cut.slice(0, space) : cut).trim()}…`
}

// The three fields, used by the plain form and by the review step of the guided chat.
export function RequestFields({
  values,
  errors,
  onChange,
  onSubmit,
  sending,
  firstFieldRef,
  idPrefix,
  compact,
}: {
  values: Values
  errors: Errors
  onChange: (name: FieldName, value: string) => void
  onSubmit: () => void
  sending: boolean
  firstFieldRef?: Ref<HTMLButtonElement>
  idPrefix: string
  compact?: boolean
}) {
  const { t, mail } = useI18n()
  const id = (name: string) => `${idPrefix}-${name}`
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        onSubmit()
      }}
      className="flex flex-col gap-5"
    >
      <FieldGroup className={cn("gap-4", compact && "grid sm:grid-cols-2")}>
        {(["email", "subject", "body"] as const).map((name) => {
          const label = name === "email" ? t("email") : name === "subject" ? t("subject") : t("message")
          const shared = {
            id: id(name),
            name,
            value: values[name],
            maxLength: LIMITS[name],
            "aria-invalid": errors[name] ? true : undefined,
            "aria-describedby": errors[name] ? id(`${name}-error`) : undefined,
            onChange: (event: { target: { value: string } }) => onChange(name, event.target.value),
          }
          return (
            <Field key={name} data-invalid={errors[name] ? true : undefined} className={cn("min-w-0 gap-1.5", compact && name === "body" && "sm:col-span-2")}>
              <FieldLabel htmlFor={id(name)} className="text-sm font-medium">
                {label}
              </FieldLabel>
              {name === "body" ? (
                <Textarea {...shared} dir="auto" rows={compact ? 3 : 6} className={compact ? "min-h-20" : "min-h-36"} />
              ) : name === "email" ? (
                <Input {...shared} type="email" autoComplete="email" inputMode="email" spellCheck={false} autoCapitalize="none" />
              ) : (
                <Input {...shared} dir="auto" />
              )}
              {errors[name] && (
                <FieldError id={id(`${name}-error`)} className="font-medium">
                  {errors[name]}
                </FieldError>
              )}
            </Field>
          )
        })}
      </FieldGroup>
      {errors.form && (
        <p role="alert" className="rounded-md border border-danger-line bg-danger-bg px-3 py-2.5 text-sm font-medium text-destructive">
          {errors.form}
        </p>
      )}
      <div className="flex flex-col gap-3 sm:flex-row-reverse sm:items-center sm:justify-between">
        <Button ref={firstFieldRef} type="submit" aria-disabled={sending || undefined} className="w-full sm:w-auto">
          {sending ? <Spinner /> : <PaperPlaneTiltIcon aria-hidden="true" weight="fill" />}
          {sending ? t("sending") : t("submit")}
        </Button>
        <p className="text-sm leading-relaxed text-muted-foreground sm:max-w-[34ch]">{mail ? t("receipt_hint_mail") : t("receipt_hint")}</p>
      </div>
    </form>
  )
}

export function Stepper({ step }: { step: number }) {
  const { t } = useI18n()
  const steps = [t("step_body"), t("subject"), t("step_email")]
  return (
    <div className="border-b border-border bg-sunken px-4 py-2.5 sm:px-5">
      <p className="sr-only">{t("step_label", { step: Math.min(step + 1, 3), total: 3 })}</p>
      <ol aria-hidden="true" className="flex items-center gap-2 text-[0.8125rem]">
        {steps.map((label, index) => {
          const done = index < step
          const current = index === step
          return (
            <li key={label} className={cn("flex min-w-0 items-center gap-2", index < steps.length - 1 && "flex-1")}>
              <span
                className={cn(
                  "grid size-5 shrink-0 place-items-center rounded-full text-[0.6875rem] font-semibold tabular transition-colors duration-200",
                  done && "bg-primary text-primary-foreground",
                  current && "bg-card text-link ring-2 ring-primary ring-inset",
                  !done && !current && "bg-card text-muted-foreground ring-1 ring-border-strong ring-inset"
                )}
              >
                {done ? <CheckIcon weight="bold" className="size-3" /> : index + 1}
              </span>
              <span className={cn("truncate", current ? "font-medium text-foreground" : "text-muted-foreground")}>{label}</span>
              {index < steps.length - 1 && <span className={cn("h-px min-w-3 flex-1 transition-colors duration-200", done ? "bg-primary" : "bg-border-strong")} />}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

export function Intro() {
  const { t } = useI18n()
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-[2.125rem] leading-[1.08] font-semibold tracking-[-0.03em] sm:text-[2.75rem]">{t("heading")}</h1>
      <p className="max-w-[36ch] text-[1.0625rem] leading-relaxed text-muted-foreground">{t("description")}</p>
      <p className="flex max-w-[44ch] gap-2.5 text-sm leading-relaxed text-muted-foreground">
        <TranslateIcon aria-hidden="true" className="mt-0.5 size-[1.125rem] shrink-0 text-foreground" />
        {t("scripts")}
      </p>
    </div>
  )
}

export function NextSteps() {
  const { t } = useI18n()
  const steps = [
    { Icon: LinkSimpleIcon, text: t("next_link") },
    { Icon: ChatsCircleIcon, text: t("next_reply") },
    { Icon: LockKeyIcon, text: t("next_private") },
  ]
  return (
    <section aria-labelledby="next-title" className="flex flex-col gap-3">
      <h2 id="next-title" className="text-sm font-semibold">
        {t("next_title")}
      </h2>
      <ol className="flex flex-col gap-3">
        {steps.map(({ Icon, text }) => (
          <li key={text} className="flex gap-3 text-[0.9375rem] leading-relaxed text-muted-foreground">
            <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-md border border-border bg-card text-foreground">
              <Icon className="size-4" />
            </span>
            <span className="pt-1">{text}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function MyTicketsLink() {
  const { lang, t } = useI18n()
  return (
    <a
      href={`/my-tickets?lang=${lang}`}
      className="group flex min-h-14 items-center gap-3 rounded-lg border border-border bg-card px-4 py-3 shadow-xs transition-colors duration-150 hover:border-border-strong hover:bg-muted/60"
    >
      <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-md bg-accent text-accent-foreground">
        <TicketIcon weight="bold" className="size-4" />
      </span>
      <span className="flex-1 font-medium">{t("my_tickets_link")}</span>
      <CaretRightIcon aria-hidden="true" className="size-4 text-muted-foreground transition-transform duration-150 group-hover:translate-x-0.5" />
    </a>
  )
}

export function DeviceTickets() {
  const { lang, t } = useI18n()
  const [items] = useState(deviceTickets)
  const [cleared, setCleared] = useState(false)
  const status = useRef<HTMLParagraphElement>(null)
  if (!items.length) return null
  return (
    <section aria-labelledby="device-title" className="flex flex-col gap-2">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="device-title" className="text-sm font-semibold">
          {t("device_title")}
        </h2>
        {!cleared && (
          <Button
            type="button"
            variant="link"
            className="text-sm"
            onClick={() => {
              forgetTickets()
              setCleared(true)
              window.setTimeout(() => status.current?.focus(), 0)
            }}
          >
            {t("device_forget")}
          </Button>
        )}
      </div>
      {cleared ? (
        <p ref={status} role="status" tabIndex={-1} className="rounded-lg border border-border bg-card px-4 py-3 text-sm text-muted-foreground outline-none">
          {t("device_forgotten")}
        </p>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">{t("device_hint")}</p>
          <ul className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-card shadow-xs">
            {items.map((item) => (
              <li key={item.reference}>
                <a href={`${item.path}?lang=${lang}`} className="flex min-h-12 items-center gap-3 px-4 py-2.5 transition-colors duration-150 hover:bg-muted/60">
                  <span className="shrink-0 font-mono text-xs text-muted-foreground tabular">{item.reference}</span>
                  <span dir="auto" className="min-w-0 flex-1 truncate text-[0.9375rem]">
                    {item.subject}
                  </span>
                  <CaretRightIcon aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                </a>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
