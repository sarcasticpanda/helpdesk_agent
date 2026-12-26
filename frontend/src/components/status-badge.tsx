import { ArrowsClockwiseIcon, ChatCircleDotsIcon, CheckCircleIcon, TrayArrowDownIcon } from "@phosphor-icons/react"

import { Badge } from "@/components/ui/badge"
import type { Status } from "@/lib/data"
import { useI18n } from "@/lib/i18n"

const LOOK = {
  open: { variant: "neutral", Icon: TrayArrowDownIcon },
  in_progress: { variant: "info", Icon: ArrowsClockwiseIcon },
  waiting: { variant: "warning", Icon: ChatCircleDotsIcon },
  resolved: { variant: "success", Icon: CheckCircleIcon },
} as const

export function StatusBadge({ status, className }: { status: Status; className?: string }) {
  const { t } = useI18n()
  const { variant, Icon } = LOOK[status] ?? LOOK.open
  return (
    <Badge variant={variant} className={className}>
      <Icon aria-hidden="true" weight="bold" />
      <span className="sr-only">{t("status")}: </span>
      {t(status)}
    </Badge>
  )
}
