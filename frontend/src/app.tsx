import type { ComponentType } from "react"
import { domAnimation, LazyMotion, MotionConfig } from "motion/react"

import type { PortalData } from "@/lib/data"
import { I18nProvider } from "@/lib/i18n"

// Each page loads only its own view. It is loaded before the portal replaces the server's page, so the customer
// never sees an empty page in between.
type View = ComponentType<{ data: never }>

export async function loadView(view: PortalData["view"]): Promise<View> {
  switch (view) {
    case "intake":
      return (await import("@/views/intake")).IntakeView as View
    case "ticket":
    case "my-ticket":
      return (await import("@/views/ticket")).TicketView as View
    case "my-email":
      return (await import("@/views/my-tickets")).MyEmailView as View
    case "my-sent":
      return (await import("@/views/my-tickets")).MySentView as View
    case "my-open":
      return (await import("@/views/my-tickets")).MyOpenView as View
    case "my-list":
      return (await import("@/views/my-tickets")).MyListView as View
    case "error":
      return (await import("@/views/error")).ErrorView as View
  }
}

export function App({ data, View }: { data: PortalData; View: View }) {
  const Page = View as ComponentType<{ data: PortalData }>
  return (
    <I18nProvider lang={data.lang} copy={data.copy} mail={data.mail} staff={data.staff}>
      {/* reducedMotion="user": with the system setting on, Motion skips movement and keeps only quick fades. */}
      <MotionConfig reducedMotion="user">
        <LazyMotion features={domAnimation} strict>
          <Page data={data} />
        </LazyMotion>
      </MotionConfig>
    </I18nProvider>
  )
}
