<template>
  <div class="flex flex-col gap-3">
    <div class="overflow-x-auto">
      <table class="border-collapse" data-test="inspection-table">
        <thead>
          <tr>
            <th class="w-12 p-1 text-xs text-muted">#</th>
            <th v-for="(_, col) in table.columns" :key="col" class="p-1 min-w-32">
              <div class="flex items-center gap-1">
                <q-input
                  v-model="table.columns[col]"
                  dense
                  outlined
                  placeholder="Název sloupce"
                  :error="!table.columns[col]?.trim()"
                  error-message="Název je povinný"
                  hide-bottom-space
                  data-test="column-name"
                />
                <CloseIconButton data-test="remove-column" @click="removeColumn(col)" />
              </div>
            </th>
            <th class="p-1">
              <q-btn
                flat
                dense
                icon="add"
                label="sloupec"
                data-test="add-column"
                @click="addColumn"
              />
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, r) in table.rows" :key="r">
            <td class="text-center font-bold text-sm">{{ r + 1 }}</td>
            <td v-for="(_, col) in row" :key="col" class="p-1">
              <q-input
                v-model="row[col]"
                dense
                outlined
                type="number"
                step="0.01"
                data-test="cell"
              />
            </td>
            <td class="p-1">
              <CloseIconButton data-test="remove-row" @click="table.rows.splice(r, 1)" />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <div>
      <q-btn flat dense icon="add" label="řádek" data-test="add-row" @click="addRow" />
    </div>

    <ConfirmDialog
      v-model:show="confirmRemove"
      title="Odebrat sloupec"
      @confirm="removeColumnAt(pendingColumn)"
    >
      Sloupec obsahuje vyplněné hodnoty, které budou ztraceny.
    </ConfirmDialog>
  </div>
</template>

<script setup lang="ts">
import CloseIconButton from '@/components/common/buttons/CloseIconButton.vue'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import { isCellFilled, type InspectionTable } from './inspection-table'
import { ref } from 'vue'

const table = defineModel<InspectionTable>({ required: true })

const confirmRemove = ref(false)
const pendingColumn = ref(0)

const addColumn = () => {
  table.value.columns.push('')
  table.value.rows.forEach((row) => row.push(null))
}

const addRow = () => {
  table.value.rows.push(table.value.columns.map(() => null))
}

const removeColumnAt = (col: number) => {
  table.value.columns.splice(col, 1)
  table.value.rows.forEach((row) => row.splice(col, 1))
}

const removeColumn = (col: number) => {
  if (table.value.rows.some((row) => isCellFilled(row[col]))) {
    pendingColumn.value = col
    confirmRemove.value = true
  } else {
    removeColumnAt(col)
  }
}
</script>
