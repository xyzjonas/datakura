<template>
  <q-dialog ref="dialogRef" @hide="onDialogHide">
    <q-card class="w-[26rem] max-w-full">
      <div class="flex flex-col gap-3 p-4">
        <div class="flex items-center">
          <span class="text-xl uppercase">Nový štítek</span>
          <q-btn flat round icon="close" class="ml-auto" @click="onDialogCancel" />
        </div>
        <q-input
          v-model="name"
          outlined
          dense
          autofocus
          label="Název"
          maxlength="100"
          hide-bottom-space
          data-test="name"
          @keyup.enter="submit"
        />
        <q-select
          v-model="target"
          :options="targets"
          option-value="target"
          option-label="label"
          emit-value
          map-options
          outlined
          dense
          label="Tisk pro doklad"
          hide-bottom-space
          data-test="target"
        />
        <div class="flex justify-end">
          <q-btn
            unelevated
            color="primary"
            label="vytvořit"
            :disable="!name.trim() || !target"
            data-test="create"
            @click="submit"
          />
        </div>
      </div>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { LabelTarget, LabelTargetSchema } from '@/client'
import { useDialogPluginComponent } from 'quasar'
import { ref } from 'vue'

const props = defineProps<{ targets: LabelTargetSchema[] }>()
defineEmits([...useDialogPluginComponent.emits])

const { dialogRef, onDialogHide, onDialogOK, onDialogCancel } = useDialogPluginComponent()
const name = ref('')
const target = ref<LabelTarget | undefined>(props.targets[0]?.target)

const submit = () => {
  if (name.value.trim() && target.value) {
    onDialogOK({ name: name.value.trim(), target: target.value })
  }
}
</script>
