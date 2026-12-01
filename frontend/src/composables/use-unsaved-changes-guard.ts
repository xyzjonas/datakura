import { useEventListener } from '@vueuse/core'
import { useQuasar } from 'quasar'
import { onBeforeUnmount, type Ref } from 'vue'
import { useRouter } from 'vue-router'

/**
 * Guards unsaved edits: asks for confirmation before in-app navigation (including query-only
 * changes such as switching settings tabs) and before the browser tab / window is closed.
 */
export const useUnsavedChangesGuard = (
  isDirty: Readonly<Ref<boolean>>,
  message = 'Máte neuložené změny. Opravdu chcete odejít a změny zahodit?',
) => {
  const $q = useQuasar()
  const router = useRouter()

  const removeGuard = router.beforeEach(
    () =>
      !isDirty.value ||
      new Promise<boolean>((resolve) => {
        $q.dialog({
          title: 'Neuložené změny',
          message,
          cancel: { label: 'Zůstat a uložit', flat: true },
          ok: { label: 'Odejít', color: 'negative', flat: true },
          persistent: true,
        })
          .onOk(() => resolve(true))
          .onCancel(() => resolve(false))
          .onDismiss(() => resolve(false))
      }),
  )
  onBeforeUnmount(removeGuard)

  useEventListener(window, 'beforeunload', (event: BeforeUnloadEvent) => {
    if (!isDirty.value) return
    event.preventDefault()
    // legacy browsers need a returnValue to show the native prompt
    event.returnValue = ''
  })
}
