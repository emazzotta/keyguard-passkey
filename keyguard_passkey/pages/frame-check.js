// Throwaway check: can the passkey answer with PRF inside the web terminal's frame, and does storage last there?
const TEST_SALT = new TextEncoder().encode('keyguard frame check')
const CHALLENGE_BYTES = 32
const STORAGE_KEY = 'keyguard.frame-check'

const $ = (id) => document.getElementById(id)
const describe = (error) => `${error?.name ?? 'Error'}: ${error?.message ?? error}`

const storageLine = () => {
  try {
    const earlier = localStorage.getItem(STORAGE_KEY)
    const now = new Date().toISOString()
    localStorage.setItem(STORAGE_KEY, now)
    const kept = localStorage.getItem(STORAGE_KEY) === now ? 'works' : 'lost the value it wrote'
    return `Storage: ${kept}, earlier visit: ${earlier ?? 'none seen'}`
  } catch (error) {
    return `Storage: blocked (${describe(error)})`
  }
}

const check = async () => {
  $('result').textContent = 'Waiting for the passkey…'
  try {
    const credential = await navigator.credentials.get({
      publicKey: {
        challenge: crypto.getRandomValues(new Uint8Array(CHALLENGE_BYTES)),
        userVerification: 'required',
        extensions: { prf: { eval: { first: TEST_SALT } } },
      },
    })
    const first = credential.getClientExtensionResults().prf?.results?.first
    $('result').textContent = first ? `Passkey: works, PRF: ${first.byteLength} bytes` : 'Passkey: works, PRF: no result'
  } catch (error) {
    $('result').textContent = `Passkey: ${describe(error)}`
  }
}

$('framed').textContent = `Framed: ${window.top === window ? 'no, opened on its own' : 'yes'}`
$('storage').textContent = storageLine()
$('check').addEventListener('click', () => check())
