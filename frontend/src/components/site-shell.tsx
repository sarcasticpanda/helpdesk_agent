import type { ReactNode } from "react"
import { ChatTextIcon, TicketIcon } from "@phosphor-icons/react"

import { BrandMark } from "@/components/team-avatar"
import { saveCarry } from "@/lib/carry"
import { LANGUAGES, useI18n } from "@/lib/i18n"
import { cn } from "@/lib/utils"

function LanguageSwitch() {
  const { lang, t } = useI18n()
  return (
    <nav aria-label={t("display_language")}>
      <ul className="flex items-center rounded-md border border-border bg-card p-0.5 shadow-xs">
        {LANGUAGES.map((language) => (
          <li key={language.code}>
            <a
              href={`?lang=${language.code}`}
              lang={language.code}
              hrefLang={language.code}
              aria-current={language.code === lang ? "page" : undefined}
              // A plain click reloads the page in the new language; what the customer typed goes with it.
              onClick={(event) => {
                if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) saveCarry()
              }}
              className={cn(
                "inline-flex min-h-11 min-w-11 items-center justify-center rounded-[6px] px-2.5 text-sm font-medium text-muted-foreground transition-colors duration-150 hover:bg-muted hover:text-foreground sm:min-h-8",
                "aria-[current=page]:bg-selected aria-[current=page]:text-selected-foreground"
              )}
            >
              {language.name}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}

export function SiteShell({ children, place, width = "wide" }: { children: ReactNode; place: "support" | "my-tickets"; width?: "wide" | "narrow" }) {
  const { lang, t } = useI18n()
  const other =
    place === "support"
      ? { href: `/my-tickets?lang=${lang}`, label: t("my_title"), Icon: TicketIcon }
      : { href: `/?lang=${lang}`, label: t("form"), Icon: ChatTextIcon }
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="fixed top-2 left-2 z-50 -translate-y-24 rounded-md bg-card px-4 py-2.5 font-medium text-link shadow-panel transition-transform focus:translate-y-0"
      >
        {t("skip")}
      </a>
      <header className="border-b border-border bg-background">
        <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-2 px-4 sm:gap-3 sm:px-6">
          <a href={`/?lang=${lang}`} className="-ml-1 flex min-h-11 items-center gap-2 rounded-md px-1 font-semibold tracking-tight">
            <BrandMark />
            <span className="max-[419px]:sr-only">Deskline</span>
          </a>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <a
              href={other.href}
              className="inline-flex min-h-11 items-center gap-2 rounded-md px-2.5 text-sm font-medium text-foreground transition-colors duration-150 hover:bg-muted sm:min-h-10"
            >
              <other.Icon aria-hidden="true" className="size-[1.125rem] text-muted-foreground" />
              <span className="max-sm:sr-only">{other.label}</span>
            </a>
            <LanguageSwitch />
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1} className={cn("mx-auto w-full flex-1 px-4 pt-6 pb-12 outline-none sm:px-6 sm:pt-10 sm:pb-16", width === "wide" ? "max-w-6xl" : "max-w-xl")}>
        {children}
      </main>
      <SiteFooter />
    </div>
  )
}

function SiteFooter() {
  const { t, staff } = useI18n()
  return (
    <footer className="border-t border-border">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-6 gap-y-1 px-4 py-5 text-sm text-muted-foreground sm:px-6">
        <p>{t("meta")}</p>
        <a href={staff ? "/staff/queues" : "/staff/sign-in"} className="inline-flex min-h-11 items-center underline-offset-4 hover:text-foreground hover:underline sm:min-h-0">
          {t("staff")}
        </a>
      </div>
    </footer>
  )
}
