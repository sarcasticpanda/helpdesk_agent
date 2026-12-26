# Third-party code in the customer portal

Everything the portal ships is listed here with its licence. All of it is MIT, Apache-2.0 or the SIL Open Font
Licence. Nothing in the built files loads from another site, collects telemetry, runs `eval`, or injects a
`<style>` element at runtime.

## Packages in the built bundle

| Package | Version | Licence | Used for |
| --- | --- | --- | --- |
| react, react-dom | 19.3.1 | MIT | The pages |
| motion (`motion/react`, `LazyMotion` with `domAnimation`) | 15.0.3 | MIT | The helper's blink, wave and success moment, message entrances, the typing dots |
| @phosphor-icons/react | 2.1.10 | MIT | Icons |
| radix-ui (only `Slot`, `Label`, `Separator`) | 1.10.0 | MIT | Accessible primitives under the shadcn/ui components |
| class-variance-authority | 0.7.1 | Apache-2.0 | Component variants |
| clsx | 2.1.1 | MIT | Class names |
| tailwind-merge | 3.7.3 | MIT | Class names |

No Radix Dialog, Sheet, Select, Popover or Tooltip is used: their scroll lock and positioning add `<style>`
elements at runtime, which the `default-src 'self'` policy refuses.

## Build tools (not shipped)

| Package | Version | Licence |
| --- | --- | --- |
| vite | 8.4.6 | MIT |
| @vitejs/plugin-react | 6.4.0 | MIT |
| tailwindcss, @tailwindcss/vite | 4.3.5 | MIT |
| tw-animate-css | 1.5.0 | MIT |
| typescript | 7.1.2 | Apache-2.0 |
| @types/react, @types/react-dom, @types/node | 19.3.4, 19.3.0, 26.6.12 | MIT |

## Components copied into `src/components/ui`

These came from the official shadcn/ui registry (MIT, https://ui.shadcn.com) with `npx shadcn@latest add`, and
were then restyled for Deskline: button, badge, input, textarea, label, separator, field, alert, spinner, empty,
and the chat components bubble, message and marker. The registry versions import `cn` from the npm package `cn`
and the spinner used lucide-react; both were replaced (our own `cn` in `src/lib/utils.ts`, Phosphor icons).

The helper avatar, typing indicator, status badge, composer, thread, copy-link card and page layouts are our own.

## 21st.dev

The brief asked for 21st.dev components. Its registry (`https://21st.dev/r/<author>/<component>`) now answers
"Authentication required" to the shadcn CLI without a 21st.dev API key, and no key was available, so none were
added. The chat bubble, message and marker components above, from the shadcn registry, fill the same place. To
try 21st.dev components later, set a 21st.dev key as the CLI documents, add the component, read its code, and
keep it only if it makes no network calls, collects nothing, uses no `eval` and injects no styles.

## Fonts

Geist and Geist Mono (SIL Open Font Licence 1.1, `app/static/fonts/OFL.txt`), served from `/static/fonts/`. Hindi
and Bangla use the system's fonts: Nirmala UI on Windows, Noto Sans Devanagari and Noto Sans Bengali elsewhere.
