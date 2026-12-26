import { useEffect, useLayoutEffect, useRef, type ReactNode, type Ref } from "react"
import { PaperPlaneRightIcon } from "@phosphor-icons/react"

import { Button } from "@/components/ui/button"
import { Spinner } from "@/components/ui/spinner"
import { cn } from "@/lib/utils"

// The message box: a field that grows with its text, and a send button. In the guided chat, Enter sends and
// Shift and Enter start a new line (on touch screens Enter always starts a new line, as phone keyboards expect).
// On the ticket page, Ctrl or Cmd and Enter send, because replies there tend to be longer.

interface ComposerProps {
  id: string
  label: string
  labelHidden?: boolean
  value: string
  onChange: (value: string) => void
  onSubmit: () => void
  busy?: boolean
  disabled?: boolean
  submitLabel: string
  busyLabel?: string
  iconOnly?: boolean
  enterSends?: boolean
  multiline?: boolean
  type?: "text" | "email"
  maxLength: number
  autoComplete?: string
  inputMode?: "text" | "email"
  placeholder?: string
  hint?: ReactNode
  error?: string | null
  fieldRef?: Ref<HTMLTextAreaElement | HTMLInputElement>
  className?: string
}

const MAX_HEIGHT = 240

export function Composer(props: ComposerProps) {
  const {
    id, label, labelHidden, value, onChange, onSubmit, busy, disabled, submitLabel, busyLabel, iconOnly, enterSends, multiline = true,
    type = "text", maxLength, autoComplete, inputMode, placeholder, hint, error, fieldRef, className,
  } = props
  const area = useRef<HTMLTextAreaElement | null>(null)
  const coarse = useRef(false)

  useEffect(() => {
    coarse.current = window.matchMedia("(pointer: coarse)").matches
  }, [])

  useLayoutEffect(() => {
    const element = area.current
    if (!element) return
    element.style.height = "auto"
    element.style.height = `${Math.min(element.scrollHeight + 2, MAX_HEIGHT)}px`
  }, [value, multiline])

  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined
  const setRef = (element: HTMLTextAreaElement | HTMLInputElement | null) => {
    if (element instanceof HTMLTextAreaElement) area.current = element
    if (typeof fieldRef === "function") fieldRef(element)
    else if (fieldRef) (fieldRef as { current: HTMLTextAreaElement | HTMLInputElement | null }).current = element
  }
  const fieldClass =
    "block w-full min-w-0 resize-none bg-transparent px-3.5 py-3 text-base leading-relaxed text-foreground outline-none placeholder:text-muted-foreground"

  return (
    <form
      noValidate
      className={cn("flex flex-col gap-1.5", className)}
      onSubmit={(event) => {
        event.preventDefault()
        if (!busy && !disabled) onSubmit()
      }}
    >
      <label htmlFor={id} className={cn("text-sm font-medium", labelHidden && "sr-only")}>
        {label}
      </label>
      <div
        className={cn(
          "flex items-end gap-2 rounded-lg border border-input bg-card pr-1.5 pb-1.5 shadow-xs transition-colors duration-150 has-[:focus-visible]:border-ring has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-1 has-[:focus-visible]:outline-ring",
          error && "border-destructive has-[:focus-visible]:border-destructive has-[:focus-visible]:outline-destructive"
        )}
      >
        {multiline ? (
          <textarea
            ref={setRef}
            id={id}
            name="body"
            rows={1}
            dir="auto"
            value={value}
            maxLength={maxLength}
            placeholder={placeholder}
            disabled={disabled}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={cn(fieldClass, "max-h-60 min-h-12")}
            onChange={(event) => onChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key !== "Enter" || event.nativeEvent.isComposing) return
              const sendNow = enterSends ? !event.shiftKey && !coarse.current : event.ctrlKey || event.metaKey
              if (sendNow) {
                event.preventDefault()
                event.currentTarget.form?.requestSubmit()
              }
            }}
          />
        ) : (
          <input
            ref={setRef}
            id={id}
            name={type === "email" ? "email" : "subject"}
            type={type}
            dir="auto"
            value={value}
            maxLength={maxLength}
            autoComplete={autoComplete}
            inputMode={inputMode}
            spellCheck={type === "email" ? false : undefined}
            autoCapitalize={type === "email" ? "none" : undefined}
            placeholder={placeholder}
            disabled={disabled}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy}
            className={cn(fieldClass, "h-12")}
            onChange={(event) => onChange(event.target.value)}
          />
        )}
        <Button
          type="submit"
          size={iconOnly ? "icon" : "default"}
          disabled={disabled}
          aria-disabled={busy || undefined}
          aria-label={iconOnly ? (busy ? busyLabel ?? submitLabel : submitLabel) : undefined}
          className={cn("shrink-0", iconOnly ? "size-11 sm:size-10" : "h-11 sm:h-10")}
        >
          {busy ? <Spinner /> : iconOnly ? <PaperPlaneRightIcon weight="fill" /> : null}
          {!iconOnly && <span>{busy ? busyLabel ?? submitLabel : submitLabel}</span>}
        </Button>
      </div>
      <div className="min-h-5 text-sm">
        {error ? (
          <p id={`${id}-error`} className="font-medium text-destructive" role="alert">
            {error}
          </p>
        ) : hint ? (
          <p id={`${id}-hint`} className="text-muted-foreground">
            {hint}
          </p>
        ) : null}
      </div>
    </form>
  )
}
