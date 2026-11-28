<script setup lang="ts">
import Button from 'primevue/button'
</script>

<template>
  <div class="card">
    <h1>Página não encontrada</h1>
    <p class="muted">O endereço acessado não existe.</p>
    <RouterLink :to="{ name: 'dashboard' }">
      <Button label="Voltar ao dashboard" icon="pi pi-arrow-left" />
    </RouterLink>
  </div>
</template>
