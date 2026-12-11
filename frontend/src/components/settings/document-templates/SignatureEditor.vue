<template>
  <LayoutBlock v-model:enabled="model.enabled" title="Podpis" toggleable>
    <LogoUpload
      v-model="image"
      name="signature"
      label="Podpis / razítko (PNG, JPEG, GIF, WebP)"
      alt="Podpis"
      hint="Tiskne se vpravo za poslední položkou protokolu."
    />
    <q-input
      v-model="model.signee"
      outlined
      dense
      hide-bottom-space
      label="Podepsal (nepovinné)"
      maxlength="200"
      data-test="signee"
    />
  </LayoutBlock>
</template>

<script setup lang="ts">
import type { SignatureBlockSchema } from '@/client'
import LayoutBlock from './LayoutBlock.vue'
import LogoUpload from './LogoUpload.vue'

/** The settings of the block; the image itself is stored with the page (`page.signature`). */
const model = defineModel<Required<SignatureBlockSchema>>({ required: true })
const image = defineModel<string | null>('image', { required: true })
</script>
