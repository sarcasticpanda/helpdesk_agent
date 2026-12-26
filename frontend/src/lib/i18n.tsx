import { createContext, useContext, type ReactNode } from "react"

import type { Language } from "@/lib/data"

export const LANGUAGES: { code: Language; name: string }[] = [
  { code: "en", name: "English" },
  { code: "hi", name: "हिंदी" },
  { code: "bn", name: "বাংলা" },
]

// Locales for dates and times. Bangla shows Bengali digits; Hindi and English show Latin digits, as is usual in India.
export const LOCALES: Record<Language, string> = { en: "en-IN", hi: "hi-IN", bn: "bn-IN" }

interface I18n {
  lang: Language
  t: (key: string, values?: Record<string, string | number>) => string
  /** Customer email is on, so receipts and links are also emailed. */
  mail: boolean
  /** A staff member is signed in on this browser. */
  staff: boolean
}

const I18nContext = createContext<I18n>({ lang: "en", t: (key) => key, mail: false, staff: false })

export function I18nProvider({ lang, copy, mail, staff, children }: { lang: Language; copy: Record<string, string>; mail: boolean; staff: boolean; children: ReactNode }) {
  const t = (key: string, values?: Record<string, string | number>) => {
    const text = copy[key] ?? ""
    return values ? text.replace(/\{(\w+)\}/g, (match, name: string) => (name in values ? String(values[name]) : match)) : text
  }
  return <I18nContext.Provider value={{ lang, t, mail, staff }}>{children}</I18nContext.Provider>
}

export const useI18n = () => useContext(I18nContext)
