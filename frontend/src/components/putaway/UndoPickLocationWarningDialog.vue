<template>
  <q-dialog v-model="show" persistent>
    <q-card class="w-full max-w-lg border-4 border-warning" data-test="undo-pick-warning">
      <div class="p-6 flex flex-col items-center gap-4 text-center">
        <q-icon name="sym_o_warning" color="warning" size="5rem" />
        <span class="text-3xl font-bold uppercase">Původní pozice neexistuje</span>
        <div class="text-lg">
          Položka byla vrácena na pozici
          <span class="font-bold text-2xl block my-2" data-test="fallback-location">
            {{ locationCode }}
          </span>
          Přemístěte ji prosím na správné místo pomocí funkce <b>Přesun</b> (transfer / move).
        </div>
        <q-btn
          unelevated
          color="warning"
          label="Rozumím"
          class="w-full h-[3.5rem]"
          data-test="fallback-ack"
          v-close-popup
        />
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
defineProps<{ locationCode: string }>()

const show = defineModel<boolean>('show', { default: false })
</script>
