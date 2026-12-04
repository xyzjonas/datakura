<template>
  <ForegroundPanel class="flex flex-col gap-3">
    <template #header>
      <div class="flex w-full flex-nowrap items-center">
        <span class="text-xs text-muted">ÚDAJE DOBROPISU</span>
        <q-btn
          v-if="!editing"
          class="ml-auto"
          flat
          dense
          size="sm"
          color="primary"
          icon="edit"
          data-test="edit-header"
          @click="startEditing"
        />
      </div>
    </template>

    <template v-if="editing">
      <q-input v-model="form.reason" label="Důvod" outlined dense data-test="reason" />
      <q-input
        v-model="form.note"
        label="Poznámka"
        type="textarea"
        autogrow
        outlined
        dense
        data-test="note"
      />
      <q-input
        v-if="note.state === 'confirmed'"
        v-model="form.confirmed_date"
        label="Datum potvrzení"
        type="date"
        outlined
        dense
        data-test="confirmed-date"
      />
      <div class="flex justify-end gap-2">
        <q-btn flat label="Zrušit" :disable="saving" @click="editing = false" />
        <q-btn
          unelevated
          color="primary"
          label="Uložit"
          :loading="saving"
          :disable="note.state === 'confirmed' && !form.confirmed_date"
          data-test="save-header"
          @click="emit('save', { ...form })"
        />
      </div>
    </template>
    <template v-else>
      <div>
        <div class="text-xs uppercase text-gray-5">Důvod</div>
        <div class="mt-1 font-semibold">{{ note.reason || '-' }}</div>
      </div>
      <div v-if="note.confirmed_date">
        <div class="text-xs uppercase text-gray-5">Potvrzeno</div>
        <div class="mt-1 font-semibold">{{ note.confirmed_date }}</div>
      </div>
      <div class="rounded bg-[#f7fafc] p-3 text-sm text-gray-6">
        {{ note.note || 'Bez poznámky' }}
      </div>
    </template>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { CreditNoteSchema, CreditNoteUpdateSchema } from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { ref } from 'vue'

const props = defineProps<{ note: CreditNoteSchema; saving?: boolean }>()
const emit = defineEmits<{ save: [header: CreditNoteUpdateSchema] }>()

const editing = defineModel<boolean>('editing', { default: false })
const form = ref<CreditNoteUpdateSchema>({})

const startEditing = () => {
  form.value = {
    reason: props.note.reason ?? '',
    note: props.note.note ?? '',
    confirmed_date: props.note.confirmed_date ?? null,
  }
  editing.value = true
}
</script>
