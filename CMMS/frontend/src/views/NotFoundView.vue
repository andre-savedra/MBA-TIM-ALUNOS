<script setup lang="ts">
import Button from 'primevue/button'
</script>

<template>
  <div class="card">
    <div class="empty-state" style="padding: 56px 16px">
      <i class="pi pi-compass" style="font-size: 2.4rem"></i>
      <h2 style="margin: 8px 0">Página não encontrada</h2>
      <p>O endereço acessado não existe no CMMS.</p>
      <RouterLink :to="{ name: 'dashboard' }">
        <Button label="Voltar aos dashboards" icon="pi pi-arrow-left" text />
      </RouterLink>
    </div>
  </div>
</template>
