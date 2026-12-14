<template>
  <div class="flex flex-col gap-1">
    <h3 class="text-xs uppercase mb-1">Přílohy</h3>
    <div
      v-for="attachment in attachments"
      :key="attachment.id"
      class="flex items-center justify-between gap-2"
    >
      <span class="flex items-center gap-1 min-w-0">
        <q-icon name="sym_o_attach_file" color="primary" />
        <a
          :href="resolveUrl(attachment.url)"
          target="_blank"
          rel="noopener"
          class="link truncate"
          >{{ attachment.name }}</a
        >
        <span v-if="attachment.type === 'invoice'" class="text-xs text-muted">(faktura)</span>
      </span>
      <span class="flex items-center shrink-0">
        <q-btn
          flat
          dense
          round
          size="sm"
          icon="sym_o_download"
          :href="resolveUrl(attachment.url)"
          :download="attachment.name"
        />
        <q-btn
          flat
          dense
          round
          size="sm"
          icon="sym_o_delete"
          color="negative"
          @click="remove(attachment)"
        />
      </span>
    </div>
    <span v-if="!attachments.length" class="text-xs text-muted">Žádné přílohy</span>
    <input ref="fileInput" type="file" multiple class="hidden" @change="onFilesSelected" />
    <q-btn
      flat
      dense
      no-caps
      size="sm"
      icon="sym_o_upload"
      label="Přidat přílohu"
      class="self-start"
      :loading="loading"
      @click="fileInput?.click()"
    />
  </div>
</template>

<script setup lang="ts">
import { resolveUrl } from '@/utils/api-base-url'
import {
  addInboundOrderAttachment,
  addManufacturingOrderAttachment,
  addOutboundOrderAttachment,
  deleteInboundOrderAttachment,
  deleteManufacturingOrderAttachment,
  deleteOutboundOrderAttachment,
  listInboundOrderAttachments,
  listManufacturingOrderAttachments,
  listOutboundOrderAttachments,
} from '@/client/sdk.gen'
import type { OrderAttachmentSchema } from '@/client'
import { useApi } from '@/composables/use-api'
import { formDataBodySerializer } from '@/client/client'
import { ref, watch } from 'vue'
import type { OrderAttachmentKind } from './order-attachments'

const props = defineProps<{
  kind: OrderAttachmentKind
  orderCode: string
}>()

const { onResponse } = useApi()

const attachments = ref<OrderAttachmentSchema[]>([])
const loading = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

const SDK = {
  inbound: {
    list: listInboundOrderAttachments,
    add: addInboundOrderAttachment,
    remove: deleteInboundOrderAttachment,
  },
  outbound: {
    list: listOutboundOrderAttachments,
    add: addOutboundOrderAttachment,
    remove: deleteOutboundOrderAttachment,
  },
  manufacturing: {
    list: listManufacturingOrderAttachments,
    add: addManufacturingOrderAttachment,
    remove: deleteManufacturingOrderAttachment,
  },
} as const

const load = async () => {
  const data = onResponse(await SDK[props.kind].list({ path: { order_code: props.orderCode } }))
  attachments.value = data?.data ?? []
}

const onFilesSelected = async (event: Event) => {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  loading.value = true
  try {
    for (const file of files) {
      onResponse(
        await SDK[props.kind].add({
          ...formDataBodySerializer,
          headers: { 'Content-Type': null },
          path: { order_code: props.orderCode },
          body: { file },
        }),
      )
    }
  } finally {
    loading.value = false
  }
  await load()
}

const remove = async (attachment: OrderAttachmentSchema) => {
  onResponse(
    await SDK[props.kind].remove({
      path: { order_code: props.orderCode, attachment_id: attachment.id },
    }),
  )
  await load()
}

watch(() => [props.kind, props.orderCode], load, { immediate: true })
</script>
