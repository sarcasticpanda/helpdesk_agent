import { useEffect, useRef, useState } from "react"
import { AnimatePresence, m } from "motion/react"
import { CheckIcon, CopyIcon, LinkSimpleIcon } from "@phosphor-icons/react"

import { Button } from "@/components/ui/button"
import { useI18n } from "@/lib/i18n"

// The private link card: why to keep the link, the link itself, and a copy button. Copying needs a secure page
// (https or localhost); elsewhere the button is left out and the card says to copy the link from the box.

export function PrivateLinkCard() {
  const { t, mail } = useI18n()
  const [copied, setCopied] = useState(false)
  const [status, setStatus] = useState("")
  const canCopy = typeof navigator !== "undefined" && !!navigator.clipboard && window.isSecureContext
  const link = window.location.href
  const timer = useRef(0)
  useEffect(() => () => window.clearTimeout(timer.current), [])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link)
      setCopied(true)
      setStatus(t("copied"))
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => setCopied(false), 2400)
    } catch {
      setStatus(t("copy_fallback"))
    }
  }

  return (
    <section aria-labelledby="link-title" className="rounded-lg border border-border bg-card p-4 shadow-sm sm:p-5">
      <div className="flex items-start gap-3">
        <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-md bg-accent text-accent-foreground">
          <LinkSimpleIcon weight="bold" className="size-[1.125rem]" />
        </span>
        <div className="min-w-0">
          <h2 id="link-title" className="font-semibold">
            {t("link_title")}
          </h2>
          <p className="mt-0.5 text-sm leading-relaxed text-muted-foreground">{mail ? t("private_mail") : t("private")}</p>
        </div>
      </div>
      <div className="mt-4 flex flex-col gap-2">
        <input
          readOnly
          value={link}
          aria-label={t("link_title")}
          onFocus={(event) => event.currentTarget.select()}
          className="h-11 w-full min-w-0 truncate rounded-md border border-border bg-sunken px-3 font-mono text-[0.8125rem] text-muted-foreground outline-none focus-visible:border-ring focus-visible:outline-2 focus-visible:-outline-offset-1 focus-visible:outline-ring sm:h-10"
        />
        {canCopy && (
          <Button type="button" variant="outline" onClick={copy} className="w-full">
            <span className="relative grid size-[1.125rem] place-items-center">
              <AnimatePresence initial={false}>
                <m.span
                  key={copied ? "done" : "copy"}
                  initial={{ opacity: 0, scale: 0.6 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.6 }}
                  transition={{ duration: 0.16, ease: [0.2, 0, 0, 1] }}
                  className="absolute inset-0 grid place-items-center"
                >
                  {copied ? <CheckIcon weight="bold" className="size-[1.125rem] text-link" /> : <CopyIcon className="size-[1.125rem]" />}
                </m.span>
              </AnimatePresence>
            </span>
            <span className="truncate">{t("copy")}</span>
          </Button>
        )}
      </div>
      <p role="status" className="mt-2 min-h-5 text-sm text-muted-foreground">
        {canCopy ? status : t("copy_fallback")}
      </p>
    </section>
  )
}
