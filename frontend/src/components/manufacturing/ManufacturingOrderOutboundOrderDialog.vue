<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <div class="p-4 flex flex-col gap-3">
        <div class="w-full flex justify-start items-center gap-2">
          <span class="text-2xl uppercase">Objednávka (OP)</span>
          <q-btn flat round icon="close" v-close-popup class="ml-auto" />
        </div>
        <OutboundOrderSearchSelect v-model="selected" hint="Prázdné = odpojit objednávku" />
        <q-btn
          unelevated
          color="primary"
          label="uložit"
          class="h-[3rem]"
          @click="emit('save', selected?.code ?? null)"
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { ManufacturingOrderOutboundOrderRefSchema } from '@/client'
import OutboundOrderSearchSelect from '@/components/selects/OutboundOrderSearchSelect.vue'
import { ref, watch } from 'vue'

const props = defineProps<{ current?: ManufacturingOrderOutboundOrderRefSchema | null }>()
const showDialog = defineModel<boolean>('show', { default: false })
const emit = defineEmits<{ (e: 'save', code: string | null): void }>()

const selected = ref<ManufacturingOrderOutboundOrderRefSchema | null>(props.current ?? null)

watch(showDialog, (open) => {
  if (open) selected.value = props.current ?? null
})
</script>
