import { useQuasar } from 'quasar'

async function writeText(text: string): Promise<boolean> {
  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // fall through to the legacy fallback
    }
  }
  return legacyCopy(text)
}

// navigator.clipboard is unavailable in non-secure contexts (plain HTTP / LAN)
// and in some WebViews - fall back to a hidden textarea + execCommand.
function legacyCopy(text: string): boolean {
  if (typeof document === 'undefined' || typeof document.execCommand !== 'function') return false
  const textarea = document.createElement('textarea')
  textarea.value = text
  textarea.setAttribute('readonly', '')
  textarea.style.position = 'fixed'
  textarea.style.top = '0'
  textarea.style.left = '-9999px'
  textarea.style.opacity = '0'
  document.body.appendChild(textarea)
  try {
    textarea.select()
    textarea.setSelectionRange(0, text.length)
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    document.body.removeChild(textarea)
  }
}

export const useQuasarClipboard = () => {
  const $q = useQuasar()

  async function copy(text: string): Promise<boolean> {
    const ok = await writeText(text)
    if (ok) {
      $q.notify({
        type: 'positive',
        message: text,
        caption: 'Zkopírováno  do schránky',
        timeout: 1000,
      })
    } else {
      $q.notify({
        type: 'negative',
        message: 'Kopírování do schránky se nezdařilo',
        timeout: 2000,
      })
    }
    return ok
  }

  return {
    copy,
  }
}
