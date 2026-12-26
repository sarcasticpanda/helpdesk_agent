# Customer portal

The customer screens (request support, the private ticket page, My tickets, and customer error pages) are React
pages over the server-rendered ones. The server still renders every page in full; the React app replaces it when
scripts run, and the server's page is what customers get when scripts are off or the bundle fails.

## Building

The source is in `frontend/` (TypeScript, Vite, Tailwind CSS v4, shadcn/ui components, Motion, Phosphor icons).
The built files are committed in `app/static/portal/`, so the app, the Docker image and the release zip never need
Node.

```sh
cd frontend
npm ci
npm run build   # type check, then write app/static/portal/ (hashed files, manifest.json, boot.css)
```

`npm run watch` rebuilds on every change; the app picks up the new manifest without a restart. Commit
`app/static/portal/` together with the source change. The entry bundle is about 101 KB gzipped (React, Motion);
each page loads only its own view, about 120 to 140 KB gzipped in all.

## How a page mounts

1. Customer templates extend `app/templates/portal_base.html` instead of `base.html`. It is the customer half of
   `base.html` with three additions, all made only when `app/static/portal/manifest.json` exists
   (`app/portal.py`, `portal_assets()`):
   * the built script as `<script type="module">`, and the built stylesheet with `media="not all"`, so it never
     touches the server's page;
   * `boot.css` with `media="(scripting: enabled)"`, which hides the server's page for up to three seconds while
     the bundle starts, so the old page doesn't flash;
   * `<div id="portal-root">` and the page's starting state as `<script type="application/json" id="portal-data">`.
     The block is data, never run, and its JSON is escaped so no text in it can end the element.
2. The bundle (`frontend/src/main.tsx`) reads the state, loads the page's view and waits for its stylesheet, then
   switches its stylesheet on and `main.css` off, takes the server's page out and renders in one step.
3. If anything fails, `restoreFallback()` (`frontend/src/lib/boot.ts`) puts the server's page and `main.css` back.
   With scripts off, nothing above applies and the server's page is the whole page.

Each template passes its own state through `portal_data(view, ...)`: the view name, the language and its words
(`customer_copy.py`, without the email texts), whether mail is on, the error and the field it belongs to, and the
page's data (the ticket summary and public messages only, never staff names or internal notes).

The language links are plain links with `?lang=`, so every URL works as before. What the customer typed travels
with them in `sessionStorage` (`deskline-typed`, the same format `customer.js` uses). The tickets on this device
are kept in `localStorage` under `deskline-tickets`, the same list the server page's script keeps.

Light is the default. Dark applies only when the browser chose it (`localStorage` key `deskline-theme`, the same
choice as the staff workspace's switch), which sets `<html data-theme="dark">`.

## JSON endpoints

All in `app/routes/portal_api.py`. Requests must be `application/json` objects with only the expected keys and at
most 64 KB (`415`, `400`, `413` otherwise); a page on another site can't send that without a preflight this app never
allows. Errors are `{"error": "...", "field": "..."}` in the customer's language (`?lang=` or `ui_language`). Rate
limits are the ones the page forms use, counted together with them.

| Method and path | What it does |
| --- | --- |
| `POST /portal-api/tickets` | New ticket: `email`, `subject`, `body`, `ui_language`, `request_id`. Returns `201 {reference, url}`. |
| `GET /portal-api/customer/{token}` | The ticket and its public messages, for the private page to refresh. |
| `POST /portal-api/customer/{token}/messages` | A customer reply: `body`, `action_id`. Reopens a waiting or resolved ticket. |
| `POST /portal-api/my-tickets/link` | Ask for a sign-in link: `email`. Every valid address gets the same `202`. |
| `POST /my-tickets/open/{token}/confirm` | The sign-in button: `confirm` must match this browser's confirm cookie. Sets the session cookie. |
| `GET /my-tickets/api/tickets` | The signed-in address's tickets (`401` when signed out). |
| `GET /my-tickets/api/tickets/{reference}` | One of them with its public messages (`404` for any other ticket). |
| `POST /my-tickets/api/tickets/{reference}/messages` | A reply: `body`, `action_id`, `csrf`. |
| `POST /my-tickets/api/sign-out` | Ends the session: `csrf`. |

The My tickets endpoints sit under `/my-tickets` because the session cookie is scoped to that path, and the confirm
endpoint under `/my-tickets/open` for the confirm cookie. Paths with a private token are logged as
`/portal-api/customer/...` and `/my-tickets/open/...` (`safe_path` in `app/main.py`).

### A ticket is created once

The page sends each request with a random `request_id` and refuses a second click while one is on its way. The server
also remembers each `request_id` for an hour (`portal_requests`, migration 008): the id is claimed in a write
transaction before the ticket is made, a retry of the same id returns the first ticket (`200`, `"repeat": true`), a
retry while the first is still being made gets `409`, and the same id with different details gets `409`. Only a digest
of the id is stored, and the private link token is stored sealed with the id, so the table can't open any ticket.

## Security

The content security policy stays `default-src 'self'`. Nothing in the bundle runs inline code, uses `eval`, loads
from another site, or adds `<style>` elements at runtime: no Radix Dialog, Sheet, Select, Popover or Tooltip, and no
Motion `popLayout`. Motion writes element styles through the DOM, which the policy allows. Fonts are served from
`/static/fonts/`.

## Licences

See `frontend/THIRD_PARTY.md`: React, Motion, Phosphor, Radix, Tailwind CSS, clsx, tailwind-merge (MIT),
class-variance-authority and TypeScript (Apache-2.0), shadcn/ui components (MIT), Geist (OFL).
