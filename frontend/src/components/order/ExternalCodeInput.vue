<template>
  <q-input
    v-model.trim="code"
    outlined
    bottom-slots
    :debounce="300"
    :color="duplicates.length ? 'warning' : undefined"
    data-test="external-code-input"
  >
    <template #prepend>
      <DuplicateCodeBadge :codes="duplicateCodes" />
    </template>
    <template #hint>
      <span v-if="duplicates.length" class="text-warning" data-test="external-code-warning">
        Toto číslo už je u {{ kind === 'inbound' ? 'dodavatele' : 'zákazníka' }} použito:
        {{ duplicateCodes.join(', ') }}
      </span>
      <template v-else>{{ hint }}</template>
    </template>
  </q-input>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  warehouseApiRoutesInboundOrdersGetInboundExternalCodeDuplicates as findInbound,
  warehouseApiRoutesOutboundOrdersGetOutboundExternalCodeDuplicates as findOutbound,
} from '@/client/sdk.gen'
import type { ExternalCodeDuplicateSchema } from '@/client'
import DuplicateCodeBadge from './DuplicateCodeBadge.vue'

type Props = {
  // inbound: checked against the supplier's orders, outbound: the customer's orders
  kind: 'inbound' | 'outbound'
  // supplier / customer code, the check is skipped until it is known
  partyCode?: string | null
  // the edited record itself (never reported as its own duplicate)
  excludeCode?: string | null
  hint?: string
}

const props = defineProps<Props>()
const code = defineModel<string | null | undefined>({ default: '' })

const duplicates = ref<ExternalCodeDuplicateSchema[]>([])
const duplicateCodes = computed(() => duplicates.value.map((d) => d.code))

let lastRequest = 0

// the warning is soft: any failure just hides it
const check = async () => {
  const request = ++lastRequest
  const external_code = code.value?.trim()
  if (!external_code || !props.partyCode) {
    duplicates.value = []
    return
  }
  const exclude_code = props.excludeCode ?? undefined
  try {
    const { data } =
      props.kind === 'inbound'
        ? await findInbound({
            query: { external_code, supplier_code: props.partyCode, exclude_code },
          })
        : await findOutbound({
            query: { external_code, customer_code: props.partyCode, exclude_code },
          })
    if (request === lastRequest) {
      duplicates.value = data?.data ?? []
    }
  } catch {
    if (request === lastRequest) {
      duplicates.value = []
    }
  }
}

watch(() => [code.value, props.partyCode, props.excludeCode], check, { immediate: true })
</script>
