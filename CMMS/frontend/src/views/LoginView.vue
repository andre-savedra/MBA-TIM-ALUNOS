<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'

import { errorMessage } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const email = ref('')
const password = ref('')
const error = ref('')

async function submit() {
  error.value = ''
  if (!email.value || !password.value) {
    error.value = 'Informe e-mail e senha.'
    return
  }
  try {
    await auth.login(email.value.trim(), password.value)
    const redirect = route.query.redirect as string | undefined
    router.push(redirect ? { path: redirect } : { name: 'dashboard' })
  } catch (err) {
    error.value = errorMessage(err, 'Não foi possível entrar. Verifique suas credenciais.')
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="row" style="margin-bottom: 1.25rem">
        <div class="sidebar__logo">CM</div>
        <div>
          <h1 style="margin: 0">CMMS-SENAI</h1>
          <p style="margin: 0">Gestão da manutenção industrial</p>
        </div>
      </div>

      <Message v-if="error" severity="error" :closable="false" style="margin-bottom: 1rem">
        {{ error }}
      </Message>

      <form class="stack" @submit.prevent="submit">
        <div class="field">
          <label for="email">E-mail</label>
          <InputText
            id="email"
            v-model="email"
            type="email"
            autocomplete="username"
            placeholder="seu.email@senai.br"
          />
        </div>

        <div class="field">
          <label for="password">Senha</label>
          <Password
            id="password"
            v-model="password"
            :feedback="false"
            toggle-mask
            input-id="password"
            autocomplete="current-password"
            placeholder="Sua senha"
            style="width: 100%"
            :input-style="{ width: '100%' }"
          />
        </div>

        <Button type="submit" label="Entrar" icon="pi pi-sign-in" :loading="auth.loading" />
      </form>

      <p class="small muted" style="margin-top: 1.25rem">
        Acesso restrito. Solicite credenciais ao administrador do sistema.
      </p>
    </div>
  </div>
</template>
