<template>
  <q-dialog v-model="open" @hide="typed = ''">
    <q-card class="w-110 max-w-full">
      <q-card-section class="flex flex-col gap-3">
        <h3 class="text-lg font-semibold text-negative">Opravdu si jste jistí?</h3>
        <p>
          Smažou se všechny položky, pohyby a šarže skladu <strong>{{ warehouseName }}</strong
          >. Tuto akci nelze vrátit zpět.
        </p>
        <q-input
          v-model="typed"
          outlined
          dense
          autofocus
          label="Pro potvrzení opište název skladu"
          data-test="purge-confirm-input"
          @keyup.enter="submit"
        />
      </q-card-section>
      <q-card-actions align="right">
        <q-btn flat label="zrušit" data-test="purge-confirm-cancel" v-close-popup />
        <q-btn
          color="negative"
          unelevated
          label="smazat vše"
          data-test="purge-confirm-submit"
          :disable="!matches"
          @click="submit"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ warehouseName: string }>()
const emit = defineEmits<{ confirm: [] }>()
const open = defineModel<boolean>({ required: true })

const typed = ref('')
const matches = computed(() => typed.value.trim() === props.warehouseName)

const submit = () => {
  if (!matches.value) {
    return
  }
  open.value = false
  emit('confirm')
}
</script>
