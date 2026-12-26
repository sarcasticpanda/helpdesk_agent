import type { Language } from "@/lib/data"
import { LOCALES } from "@/lib/i18n"

const parse = (iso: string) => new Date(iso)

export function formatDateTime(iso: string, lang: Language): string {
  return new Intl.DateTimeFormat(LOCALES[lang], { dateStyle: "medium", timeStyle: "short" }).format(parse(iso))
}

export function formatTime(iso: string, lang: Language): string {
  return new Intl.DateTimeFormat(LOCALES[lang], { timeStyle: "short" }).format(parse(iso))
}

const dayKey = (date: Date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`

export function sameDay(a: string, b: string): boolean {
  return dayKey(parse(a)) === dayKey(parse(b))
}

/** "Today", "Yesterday" or a date, in the page language. */
export function dayLabel(iso: string, lang: Language, now = new Date()): string {
  const date = parse(iso)
  const midnight = (value: Date) => new Date(value.getFullYear(), value.getMonth(), value.getDate()).getTime()
  const days = Math.round((midnight(date) - midnight(now)) / 86_400_000)
  if (days === 0 || days === -1) {
    const text = new Intl.RelativeTimeFormat(LOCALES[lang], { numeric: "auto" }).format(days, "day")
    return text.charAt(0).toLocaleUpperCase(LOCALES[lang]) + text.slice(1)
  }
  const sameYear = date.getFullYear() === now.getFullYear()
  return new Intl.DateTimeFormat(LOCALES[lang], { day: "numeric", month: "short", ...(sameYear ? {} : { year: "numeric" }) }).format(date)
}

/** "5 minutes ago", "yesterday", in the page language. */
export function relative(iso: string, lang: Language, now = Date.now()): string {
  const seconds = Math.round((parse(iso).getTime() - now) / 1000)
  const format = new Intl.RelativeTimeFormat(LOCALES[lang], { numeric: "auto" })
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [["second", 60], ["minute", 60], ["hour", 24], ["day", 7], ["week", 4.35], ["month", 12]]
  let value = seconds
  for (const [unit, size] of steps) {
    if (Math.abs(value) < size) return format.format(unit === "second" ? 0 : Math.round(value), unit === "second" ? "minute" : unit)
    value /= size
  }
  return format.format(Math.round(value), "year")
}
