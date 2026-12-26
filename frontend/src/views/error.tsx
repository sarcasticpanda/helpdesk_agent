import { WarningCircleIcon } from "@phosphor-icons/react"

import { SiteShell } from "@/components/site-shell"
import { Button } from "@/components/ui/button"
import type { ErrorData } from "@/lib/data"
import { useI18n } from "@/lib/i18n"

// A customer error page, in the customer's language: what went wrong and the way back.
export function ErrorView({ data }: { data: ErrorData }) {
  const { lang, t } = useI18n()
  return (
    <SiteShell place="support" width="narrow">
      <section aria-labelledby="error-title" className="rounded-lg border border-border bg-card p-6 shadow-panel sm:p-8">
        <span aria-hidden="true" className="mb-5 grid size-11 place-items-center rounded-lg bg-danger-bg text-destructive">
          <WarningCircleIcon weight="bold" className="size-6" />
        </span>
        <h1 id="error-title" className="text-[1.625rem] leading-tight font-semibold tracking-[-0.02em]">
          {t("error_title")}
        </h1>
        <p className="mt-2 text-[1.0625rem] leading-relaxed text-muted-foreground">{data.error || t("error_server")}</p>
        <Button asChild className="mt-6">
          <a href={`/?lang=${lang}`}>{t("error_back")}</a>
        </Button>
      </section>
    </SiteShell>
  )
}
