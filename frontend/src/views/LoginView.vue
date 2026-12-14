<template>
  <q-page padding class="grid content-center justify-center w-full">
    <foreground-panel class="md:w-xl">
      <q-form @submit="postLogin" autofocus class="text-center md:mx-10 my-25 flex flex-col">
        <h1 class="uppercase mb-3">Přihlášení</h1>
        <p class="text-xl mb-15 text-muted">Použíjte lokální účet pro přihlášení.</p>

        <div class="flex flex-col gap-3">
          <ServerUrlInput v-if="native" v-model="serverUrl" />
          <q-input
            outlined
            label="E-mail"
            hint="Váš email"
            v-model="email"
            type="text"
            :rules="[rules.notEmpty]"
            autocomplete="username"
          />
          <q-input
            outlined
            label="Heslo"
            hint="Vaše bezpečné heslo"
            v-model="password"
            type="password"
            :rules="[rules.notEmpty]"
            autocomplete="current-password"
          />
          <q-btn
            unelevated
            color="primary"
            type="submit"
            class="w-full h-[3.5rem] mt-3"
            :loading="loading"
            >Přihlásit</q-btn
          >
        </div>
        <span v-if="loginFailed" class="text-negative mt-5 h-6">Přihlášení selhalo...</span>
        <span v-else class="h-6"></span>
      </q-form>
    </foreground-panel>
  </q-page>
</template>

<script setup lang="ts">
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import { useAuth } from '@/composables/use-auth'
import ServerUrlInput from '@/components/ServerUrlInput.vue'
import { configureApiClient } from '@/utils/api-client'
import {
  getApiBaseUrl,
  isNativePlatform,
  normalizeBaseUrl,
  setApiBaseUrl,
} from '@/utils/api-base-url'
import { rules } from '@/utils/rules'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const { signin } = useAuth()
const router = useRouter()
const route = useRoute()

const native = isNativePlatform()
const serverUrl = ref<string>(getApiBaseUrl())
const email = ref<string>('')
const password = ref<string>('')
const loading = ref(false)
const loginFailed = ref(false)
const postLogin = async () => {
  loading.value = true
  loginFailed.value = false
  if (native) {
    // the APK has no home server - remember the one entered here and point the SDK client at it
    const baseUrl = normalizeBaseUrl(serverUrl.value)
    if (!baseUrl) {
      loading.value = false
      return
    }
    setApiBaseUrl(baseUrl)
    await configureApiClient()
  }
  signin(email.value, password.value)
    .then((isSuccess) => {
      if (!isSuccess) {
        loginFailed.value = true
        return
      }
      if (route.query.redirect) {
        const decodedRoute = JSON.parse(decodeURIComponent(route.query.redirect as string))
        router.push(decodedRoute)
      } else {
        window.location.href = '/' // using location.href to force full page reload and state reset, preventing potential issues after login
        // router.push({ name: 'home' })
      }
    })
    .finally(() => (loading.value = false))
}
</script>
