<template>
  <q-dialog v-model="showDialog" position="bottom">
    <q-card class="w-full">
      <div class="p-4">
        <div class="w-full flex items-center mb-4 gap-2">
          <span class="text-2xl uppercase">{{ title }}</span>
          <q-btn flat round icon="close" v-close-popup class="ml-auto" />
        </div>

        <q-form class="flex flex-col gap-3" @submit="onSubmit">
          <q-input v-model.trim="form.name" outlined label="Název" :rules="[rules.notEmpty]" />
          <q-input
            v-model.number="form.delivery_days"
            type="number"
            outlined
            min="0"
            clearable
            data-test="shipping-type-delivery-days"
            label="Doba doručení (pracovní dny)"
            hint="Prázdné = výchozí hodnota z Nastavení. Plánovaná expedice = termín dodání minus tyto pracovní dny."
          />
          <ToggleRow
            v-model="form.is_personal_pickup"
            data-test="shipping-type-personal-pickup"
            label="Osobní odběr"
            description="Zákazník si zboží vyzvedne sám (bez dopravce). Po dokončení výdejky se mu nabídne odeslání dodacího listu e-mailem - šablonu nastavíte v Nastavení › E-mailové šablony."
          />

          <div class="mt-2 flex justify-end">
            <q-btn
              type="submit"
              unelevated
              color="primary"
              :loading="loading"
              :label="submitLabel"
              class="h-[3rem] min-w-[10rem]"
            />
          </div>
        </q-form>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { ShippingTypeCreateOrUpdateSchema } from '@/client'
import ToggleRow from '@/components/customer/ToggleRow.vue'
import { rules } from '@/utils/rules'

const showDialog = defineModel<boolean>('show', { default: false })
const form = defineModel<ShippingTypeCreateOrUpdateSchema>({ required: true })

withDefaults(
  defineProps<{
    title?: string
    submitLabel?: string
    loading?: boolean
  }>(),
  {
    title: 'Typ dopravy',
    submitLabel: 'uložit',
    loading: false,
  },
)

const emit = defineEmits<{
  (e: 'submit', body: ShippingTypeCreateOrUpdateSchema): void
}>()

const onSubmit = () => {
  const days = form.value.delivery_days
  // a cleared number input may leave an empty string behind
  emit('submit', {
    ...form.value,
    delivery_days: typeof days === 'number' ? days : null,
  })
}
</script>
