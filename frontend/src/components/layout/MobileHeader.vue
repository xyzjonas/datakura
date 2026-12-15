<template>
  <q-toolbar class="flex items-center gap-2 px-2 py-1 flex-nowrap min-h-14 bg-dark-8 text-white">
    <q-btn
      flat
      round
      size="lg"
      :icon="mobileOpened ? 'sym_o_close' : 'sym_o_menu'"
      aria-label="Menu"
      data-test="mobile-menu"
      @click="mobileOpened = !mobileOpened"
    />
    <router-link :to="{ name: 'home' }" class="font-bold text-xl text-white no-underline">
      <AppLogoImage>SKLAD</AppLogoImage>
    </router-link>
    <q-space />
    <!-- <IncognitoToggleButton size="lg" /> -->
    <!-- <q-btn
      flat
      round
      size="lg"
      icon="sym_o_swap_horiz"
      aria-label="Přesun zboží"
      :to="{ name: 'warehouseTransfer' }"
    /> -->
    <q-btn
      flat
      round
      size="lg"
      icon="sym_o_more_vert"
      aria-label="Uživatel"
      data-test="mobile-user"
    >
      <q-menu auto-close>
        <q-list class="min-w-48">
          <q-item class="text-muted">
            <q-item-section>{{ user.username }}</q-item-section>
          </q-item>
          <q-separator />
          <q-item
            clickable
            class="min-h-14"
            :to="{ name: 'settings', query: { tab: 'app' } }"
            data-test="mobile-settings"
          >
            <q-item-section avatar><q-icon name="sym_o_settings" /></q-item-section>
            <q-item-section>Nastavení</q-item-section>
          </q-item>
          <q-item clickable class="min-h-14" data-test="mobile-signout" @click="signout">
            <q-item-section avatar><q-icon name="logout" /></q-item-section>
            <q-item-section>Odhlásit</q-item-section>
          </q-item>
        </q-list>
      </q-menu>
    </q-btn>
  </q-toolbar>
</template>

<script setup lang="ts">
import { useAuth } from '@/composables/use-auth'
import AppLogoImage from './AppLogoImage.vue'
import IncognitoToggleButton from './IncognitoToggleButton.vue'
import { useDrawer } from '@/composables/use-drawer'

const { mobileOpened } = useDrawer()
const { user, signout } = useAuth()
</script>
