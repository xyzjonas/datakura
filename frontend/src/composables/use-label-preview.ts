import {
  warehouseApiRoutesLabelTemplatesPreviewLabel,
  type LabelPreviewSchema,
  type LabelTarget,
} from '@/client'
import type { LabelLayout } from '@/components/settings/label-templates/types'
import { useDebounceFn } from '@vueuse/core'
import { ref, watch, type Ref } from 'vue'

/**
 * Live preview of a (draft) label layout over an item of a record. Re-renders (debounced)
 * whenever the layout changes, right away when the target, record or item change. The last
 * successful preview is kept while a render fails, so editing never blanks it.
 */
export const useLabelPreview = (
  target: Ref<LabelTarget | undefined>,
  recordCode: Ref<string | undefined>,
  itemIndex: Ref<number | undefined>,
  layout: Ref<LabelLayout | undefined>,
  delayMs = 300,
) => {
  const preview = ref<LabelPreviewSchema>()
  const failed = ref(false)
  const loading = ref(false)
  let latestRequest = 0

  const render = async () => {
    if (!target.value || !recordCode.value || itemIndex.value === undefined || !layout.value) {
      latestRequest++
      preview.value = undefined
      failed.value = false
      loading.value = false
      return
    }
    const request = ++latestRequest
    loading.value = true
    try {
      const response = await warehouseApiRoutesLabelTemplatesPreviewLabel({
        path: { target: target.value },
        body: {
          record_code: recordCode.value,
          item_index: itemIndex.value,
          layout: layout.value,
        },
      })
      if (request !== latestRequest) return // a newer render is already on its way
      const data = response.data?.data
      if (!response.response.ok || data === undefined) {
        failed.value = true
      } else {
        preview.value = data
        failed.value = false
      }
    } catch {
      if (request === latestRequest) failed.value = true
    } finally {
      if (request === latestRequest) loading.value = false
    }
  }

  const debounced = useDebounceFn(render, delayMs)
  watch(layout, () => void debounced(), { deep: true })
  // another label: nothing of the previous one may linger
  watch(target, () => (preview.value = undefined))
  // switching the record / item is not editing - show it right away
  watch([target, recordCode, itemIndex], () => void render(), { immediate: true })

  return { preview, failed, loading, refresh: render }
}
