<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import InputText from 'primevue/inputtext'
import Password from 'primevue/password'
import Button from 'primevue/button'

import { apiErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const email = ref('')
const password = ref('')
const error = ref('')
const loading = ref(false)

async function submit(): Promise<void> {
  error.value = ''
  if (!email.value || !password.value) {
    error.value = 'Informe e-mail e senha.'
    return
  }
  loading.value = true
  try {
    await auth.login(email.value, password.value)
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    await router.push(redirect)
  } catch (err) {
    error.value = apiErrorMessage(err)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (auth.isAuthenticated) void router.push({ name: 'dashboard' })
})
</script>

<template>
  <div class="login-page">
    <section class="login-hero">
      <div class="brand-mark">CS</div>
      <h1>A manutenção da sua fábrica em um só lugar.</h1>
      <p>
        Centralize solicitações, acompanhe prazos, conecte a telemetria dos ativos e dê
        visibilidade gerencial à operação.
      </p>
      <ul>
        <li><i class="pi pi-check-circle"></i> Ordens com histórico auditável</li>
        <li><i class="pi pi-check-circle"></i> Inventário hierárquico e dashboards</li>
        <li><i class="pi pi-check-circle"></i> Dados IIoT e relatórios integrados</li>
      </ul>
    </section>
    <section class="login-panel">
      <div class="login-card">
        <h2>Entrar no CMMS</h2>
        <p>Acesse com as credenciais fornecidas pelo administrador.</p>
        <div v-if="route.query.expired" class="alert warning">
          Sua sessão expirou. Entre novamente para continuar.
        </div>
        <form class="login-fields mt-4" @submit.prevent="submit">
          <div>
            <label for="email">E-mail</label>
            <InputText
              id="email"
              v-model="email"
              type="email"
              autocomplete="username"
              placeholder="voce@empresa.com"
              class="w-full"
            />
          </div>
          <div>
            <label for="password">Senha</label>
            <Password
              v-model="password"
              input-id="password"
              :feedback="false"
              toggle-mask
              autocomplete="current-password"
              placeholder="Sua senha"
              class="w-full"
            />
          </div>
          <div v-if="error" class="alert error" role="alert">{{ error }}</div>
          <Button
            type="submit"
            label="Entrar"
            icon="pi pi-sign-in"
            :loading="loading"
            class="w-full"
          />
        </form>
        <p class="muted mt-4" style="font-size: 0.78rem">
          Problemas para acessar? Procure o administrador do sistema.
        </p>
      </div>
    </section>
  </div>
</template>
