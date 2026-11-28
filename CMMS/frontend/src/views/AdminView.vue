<script setup lang="ts">
import { ref } from 'vue'
import Button from 'primevue/button'

import AdminApiKeysPanel from '@/components/admin/AdminApiKeysPanel.vue'
import AdminMcpPanel from '@/components/admin/AdminMcpPanel.vue'
import AdminMqttPanel from '@/components/admin/AdminMqttPanel.vue'
import AdminPowerBiPanel from '@/components/admin/AdminPowerBiPanel.vue'
import AdminUsersPanel from '@/components/admin/AdminUsersPanel.vue'

type AdminTab = 'users' | 'api-keys' | 'powerbi' | 'mqtt' | 'mcp'

interface AdminTabItem {
  key: AdminTab
  label: string
  icon: string
}

const tabs: AdminTabItem[] = [
  { key: 'users', label: 'Usuários', icon: 'pi pi-users' },
  { key: 'api-keys', label: 'Chaves de API', icon: 'pi pi-key' },
  { key: 'powerbi', label: 'Power BI', icon: 'pi pi-chart-bar' },
  { key: 'mqtt', label: 'MQTT / IIoT', icon: 'pi pi-wifi' },
  { key: 'mcp', label: 'Servidor MCP', icon: 'pi pi-server' },
]

const activeTab = ref<AdminTab>('users')
</script>

<template>
  <div class="page-header">
    <div>
      <h1>Administração</h1>
      <p>Gerencie usuários, chaves de API, relatórios do Power BI e o servidor MCP.</p>
    </div>
  </div>

  <div class="card">
    <div class="actions" role="tablist" aria-label="Seções de administração">
      <Button
        v-for="tab in tabs"
        :key="tab.key"
        :label="tab.label"
        :icon="tab.icon"
        :severity="activeTab === tab.key ? undefined : 'secondary'"
        :outlined="activeTab !== tab.key"
        role="tab"
        :aria-selected="activeTab === tab.key"
        @click="activeTab = tab.key"
      />
    </div>
  </div>

  <AdminUsersPanel v-if="activeTab === 'users'" />
  <AdminApiKeysPanel v-else-if="activeTab === 'api-keys'" />
  <AdminPowerBiPanel v-else-if="activeTab === 'powerbi'" />
  <AdminMqttPanel v-else-if="activeTab === 'mqtt'" />
  <AdminMcpPanel v-else />
</template>
