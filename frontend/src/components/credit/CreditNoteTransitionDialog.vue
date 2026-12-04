<template>
  <q-dialog v-model="show">
    <q-card class="w-[min(100vw,420px)]">
      <q-card-section>
        <h3 class="text-lg font-semibold">
          {{ action === 'confirmed' ? 'Potvrdit dobropis' : 'Zamítnout dobropis' }}
        </h3>
      </q-card-section>
      <q-card-section v-if="action === 'confirmed'">
        <q-input
          v-model="confirmedDate"
          type="date"
          label="Datum potvrzení"
          outlined
          dense
          data-test="confirmed-date"
        />
      </q-card-section>
      <q-card-section v-else class="text-gray-6">
        Zamítnutý dobropis již nelze potvrdit.
      </q-card-section>
      <q-card-actions align="right">
        <q-btn flat label="Zrušit" :disable="loading" @click="show = false" />
        <q-btn
          unelevated
          :color="action === 'confirmed' ? 'positive' : 'negative'"
          :label="action === 'confirmed' ? 'Potvrdit' : 'Zamítnout'"
          :loading="loading"
          :disable="action === 'confirmed' && !confirmedDate"
          data-test="transition-submit"
          @click="submit"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

defineProps<{ action: 'confirmed' | 'rejected'; loading?: boolean }>()
const emit = defineEmits<{ submit: [confirmedDate: string | undefined] }>()

const show = defineModel<boolean>('show', { default: false })
const today = () => new Date().toISOString().split('T')[0]!
const confirmedDate = ref(today())

watch(show, (opened) => {
  if (opened) {
    confirmedDate.value = today()
  }
})

const submit = (): void => {
  emit('submit', confirmedDate.value || undefined)
}
</script>
