/**
 * The approve page's own values (pins, recipients, enrolment) kept by the web terminal that frames it. WebKit keeps a framed
 * page's localStorage only until the app quits, while the terminal's own storage lasts, so the frame asks the terminal for the
 * values at start and hands it every change. The frame talks only to its parent, at the origin the browser reports for it;
 * the service's frame-ancestors already limit that parent to the named terminals.
 */

export const PREFIX = 'keyguard.'
export const REQUEST = 'keyguard-storage-request'
export const ITEMS = 'keyguard-storage'
const WAIT_MS = 1_000

/** The values each window last adopted or shared, so an unchanged set is not sent again. */
const lastShared = new WeakMap()

const parentOrigin = (win) => (win.top !== win ? win.location.ancestorOrigins?.[0] ?? null : null)

const ownItems = (storage) => {
  const items = {}
  for (let index = 0; index < storage.length; index += 1) {
    const key = storage.key(index)
    if (key?.startsWith(PREFIX)) items[key] = storage.getItem(key)
  }
  return items
}

const asItems = (data) => (data?.type === ITEMS && data.items && typeof data.items === 'object' ? data.items : null)

const sameItems = (one, other) => JSON.stringify(Object.entries(one).sort()) === JSON.stringify(Object.entries(other ?? {}).sort())

/** Fills this frame's storage from the terminal's copy; resolves at once outside a frame, after `waitMs` when no answer comes. */
export const adoptFrameStorage = (win = window, waitMs = WAIT_MS) => {
  const origin = parentOrigin(win)
  if (origin === null) return Promise.resolve()
  return new Promise((resolve) => {
    const done = () => {
      clearTimeout(timer)
      win.removeEventListener('message', take)
      resolve()
    }
    const take = (event) => {
      const items = event.source === win.parent && event.origin === origin ? asItems(event.data) : null
      if (items === null) return
      const kept = Object.fromEntries(Object.entries(items).filter(([key, value]) => key.startsWith(PREFIX) && typeof value === 'string'))
      try {
        for (const [key, value] of Object.entries(kept)) win.localStorage.setItem(key, value)
      } catch {
        // Storage refused: the page reads nothing and asks for the pins, as without a terminal.
      }
      lastShared.set(win, kept)
      done()
    }
    const timer = setTimeout(done, waitMs)
    win.addEventListener('message', take)
    win.parent.postMessage({ type: REQUEST }, origin)
  })
}

/** Hands the terminal this frame's values when they changed since they were last adopted or shared. */
export const shareFrameStorage = (win = window) => {
  const origin = parentOrigin(win)
  if (origin === null) return
  let items
  try {
    items = ownItems(win.localStorage)
  } catch {
    return
  }
  if (sameItems(items, lastShared.get(win))) return
  lastShared.set(win, items)
  win.parent.postMessage({ type: ITEMS, items }, origin)
}
