// Random ids for retries (a request id for a new ticket, an action id for a message). getRandomValues works on
// plain http too, unlike crypto.randomUUID, so a helpdesk reached by its LAN address still works.
export function randomId(bytes = 18): string {
  const data = new Uint8Array(bytes)
  crypto.getRandomValues(data)
  let text = ""
  for (const byte of data) text += String.fromCharCode(byte)
  return btoa(text).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "")
}
