<template>
  <q-btn
    outline
    no-caps
    color="grey-7"
    icon="sym_o_more_vert"
    class="!w-9 !h-9 !min-h-9 !p-0"
    data-test="document-actions"
  >
    <q-menu anchor="bottom right" self="top right" class="min-w-50">
      <q-list>
        <slot />
        <template v-if="$slots.danger">
          <q-separator />
          <slot name="danger" />
        </template>
      </q-list>
    </q-menu>
  </q-btn>
</template>
