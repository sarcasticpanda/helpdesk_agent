import { Fragment, useRef } from "react"
import { m } from "motion/react"

import { TeamAvatar } from "@/components/team-avatar"
import { Bubble, BubbleContent } from "@/components/ui/bubble"
import { Marker, MarkerContent } from "@/components/ui/marker"
import { Message, MessageAvatar, MessageContent, MessageFooter, MessageHeader } from "@/components/ui/message"
import type { Message as ThreadMessage } from "@/lib/data"
import { useI18n } from "@/lib/i18n"
import { dayLabel, formatDateTime, formatTime, sameDay } from "@/lib/time"

// The ticket conversation: the customer on the right in green, "Support team" on the left. Messages are grouped
// by day. Only messages that arrive while the page is open slide in.

export function Thread({ messages }: { messages: ThreadMessage[] }) {
  const { lang, t } = useI18n()
  // The messages already there when the page opened; anything else arrived while it was open.
  const atStart = useRef<Set<number> | null>(null)
  if (atStart.current === null) atStart.current = new Set(messages.map((message) => message.id))
  const known = atStart.current

  return (
    <ol className="flex flex-col gap-5" aria-label={t("conversation")}>
      {messages.map((message, index) => {
        const fresh = !known.has(message.id)
        const newDay = index === 0 || !sameDay(messages[index - 1].created_at, message.created_at)
        const mine = message.author === "customer"
        const speaker = mine ? t("customer") : t("agent")
        return (
          <Fragment key={message.id}>
            {newDay && (
              <li aria-hidden="true">
                <Marker variant="separator" className="text-xs">
                  <MarkerContent>{dayLabel(message.created_at, lang)}</MarkerContent>
                </Marker>
              </li>
            )}
            <m.li
              initial={fresh ? { opacity: 0, y: 10 } : false}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.32, ease: [0.2, 0, 0, 1] }}
            >
              <Message align={mine ? "end" : "start"}>
                {!mine && (
                  <MessageAvatar>
                    <TeamAvatar />
                  </MessageAvatar>
                )}
                <MessageContent>
                  {mine ? <span className="sr-only">{speaker}</span> : <MessageHeader>{speaker}</MessageHeader>}
                  <Bubble variant={mine ? "default" : "outline"} align={mine ? "end" : "start"}>
                    <BubbleContent dir="auto" lang={message.lang || undefined}>
                      {message.body}
                    </BubbleContent>
                  </Bubble>
                  <MessageFooter>
                    <time dateTime={message.created_at} title={formatDateTime(message.created_at, lang)}>
                      {formatTime(message.created_at, lang)}
                    </time>
                  </MessageFooter>
                </MessageContent>
              </Message>
            </m.li>
          </Fragment>
        )
      })}
    </ol>
  )
}
