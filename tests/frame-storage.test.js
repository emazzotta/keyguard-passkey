import { describe, expect, test } from 'bun:test'
import { adoptFrameStorage, ITEMS, REQUEST, shareFrameStorage } from '../keyguard_passkey/pages/frame-storage.js'

const TERMINAL = 'https://terminal.example'
const PIN = 'keyguard.devbox_pubkey'
const KEY = 'u3Vn0aXbTr5yCzGf6Nw9kQ2PjLm8HsEeAoD4tR1xY7I='
const NO_WAIT_MS = 20

const storage = (entries = {}) => {
  const items = new Map(Object.entries(entries))
  return {
    get length() { return items.size },
    key: (index) => [...items.keys()][index] ?? null,
    getItem: (key) => items.get(key) ?? null,
    setItem: (key, value) => items.set(key, String(value)),
    removeItem: (key) => items.delete(key),
    entries: () => Object.fromEntries(items),
  }
}

/** A framed page: its parent records what it is sent, and `answer` delivers a message as if from `source` at `origin`. */
const framed = ({ ancestors = [TERMINAL], stored = {} } = {}) => {
  const sent = []
  const listeners = new Set()
  const parent = { postMessage: (data, origin) => sent.push({ data, origin }) }
  const win = {
    parent,
    top: parent,
    location: { ancestorOrigins: ancestors },
    localStorage: storage(stored),
    addEventListener: (type, listener) => type === 'message' && listeners.add(listener),
    removeEventListener: (type, listener) => listeners.delete(listener),
  }
  const answer = (data, { source = parent, origin = TERMINAL } = {}) => {
    for (const listener of [...listeners]) listener({ data, source, origin })
  }
  return { win, sent, answer }
}

describe('adoptFrameStorage', () => {
  /** @useCase docs/service.md */
  test('should ask the terminal that frames it and keep the values it answers', async () => {
    const { win, sent, answer } = framed()

    const adopted = adoptFrameStorage(win, 5_000)
    answer({ type: ITEMS, items: { [PIN]: KEY } })
    await adopted

    expect([sent, win.localStorage.entries()]).toEqual([[{ data: { type: REQUEST }, origin: TERMINAL }], { [PIN]: KEY }])
  })

  /** @useCase docs/service.md */
  test.each([
    ['another window', { source: {} }],
    ['another origin', { origin: 'https://elsewhere.example' }],
  ])('should take nothing from %s', async (_what, from) => {
    const { win, answer } = framed()

    const adopted = adoptFrameStorage(win, NO_WAIT_MS)
    answer({ type: ITEMS, items: { [PIN]: KEY } }, from)
    await adopted

    expect(win.localStorage.entries()).toEqual({})
  })

  /** @useCase docs/service.md */
  test('should keep only its own keys with text values', async () => {
    const { win, answer } = framed()

    const adopted = adoptFrameStorage(win, 5_000)
    answer({ type: ITEMS, items: { [PIN]: KEY, 'theme': 'dark', 'keyguard.device': 7 } })
    await adopted

    expect(win.localStorage.entries()).toEqual({ [PIN]: KEY })
  })

  /** @useCase docs/service.md */
  test('should go on without the values when the terminal does not answer', async () => {
    const { win } = framed()

    await adoptFrameStorage(win, NO_WAIT_MS)

    expect(win.localStorage.entries()).toEqual({})
  })

  /** @useCase docs/service.md */
  test.each([
    ['outside a frame', (win) => {
      const page = { ...win }
      page.top = page
      return page
    }],
    ['without the origin of its parent', (win) => ({ ...win, location: {} })],
  ])('should ask nothing %s', async (_what, change) => {
    const { win, sent } = framed()

    await adoptFrameStorage(change(win), 5_000)

    expect(sent).toEqual([])
  })
})

describe('shareFrameStorage', () => {
  /** @useCase docs/service.md */
  test('should hand the terminal its own keys once they change, and only then', async () => {
    const { win, sent, answer } = framed({ stored: { theme: 'dark' } })
    const adopted = adoptFrameStorage(win, 5_000)
    answer({ type: ITEMS, items: { [PIN]: KEY } })
    await adopted

    shareFrameStorage(win)
    win.localStorage.setItem('keyguard.device', 'phone')
    shareFrameStorage(win)
    shareFrameStorage(win)

    expect(sent.slice(1)).toEqual([{ data: { type: ITEMS, items: { [PIN]: KEY, 'keyguard.device': 'phone' } }, origin: TERMINAL }])
  })
})
