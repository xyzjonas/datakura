<template>
  <q-btn-dropdown
    outline
    no-caps
    color="primary"
    label="Hromadné akce"
    icon="sym_o_checklist"
    data-test="bulk-actions"
  >
    <q-list class="min-w-50">
      <slot />
    </q-list>
  </q-btn-dropdown>
</template>
