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
            v-model.number="form.tax_rate"
            outlined
            type="number"
            label="Sazba DPH"
            suffix="%"
            min="0"
            max="100"
            step="any"
            :rules="[rules.notEmpty, validTaxRate]"
          />

          <q-input
            v-model.trim="form.analytical_account"
            outlined
            label="Analytický účet"
            hint="Kód analytického účtu pro export do účetnictví (volitelné)"
            maxlength="32"
            clearable
          />

          <q-toggle
            v-model="form.non_physical"
            color="negative"
            checked-icon="sym_o_deployed_code_off"
            label="Nefyzické zboží"
            class="mt-1 translate-x-[-4px]"
          />
          <div class="text-sm text-muted -mt-1">
            Zboží tohoto typu se nevydává ze skladu - zůstává jen v objednávce kvůli fakturaci.
          </div>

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
import type { ProductTypeCreateOrUpdateSchema } from '@/client'
import { rules } from '@/utils/rules'

const showDialog = defineModel<boolean>('show', { default: false })
const form = defineModel<ProductTypeCreateOrUpdateSchema>({ required: true })

withDefaults(
  defineProps<{
    title?: string
    submitLabel?: string
    loading?: boolean
  }>(),
  {
    title: 'Typ zboží',
    submitLabel: 'uložit',
    loading: false,
  },
)

const emit = defineEmits<{
  (e: 'submit', body: ProductTypeCreateOrUpdateSchema): void
}>()

const validTaxRate = (v: number | string) =>
  (Number(v) >= 0 && Number(v) <= 100) || 'Sazba musí být 0 - 100 %'

const onSubmit = () => {
  emit('submit', { ...form.value })
}
</script>

<style scoped></style>
