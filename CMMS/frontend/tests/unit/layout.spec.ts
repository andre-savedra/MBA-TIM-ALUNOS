import { describe, expect, it } from 'vitest'

import AppLayout from '@/layouts/AppLayout.vue'
import { mountView } from '../helpers'

describe('shell de navegação', () => {
  it('oculta a administração para perfil sem permissão', async () => {
    const { wrapper } = await mountView(AppLayout, { role: 'operador' })

    const text = wrapper.text()
    expect(text).toContain('Inventário')
    expect(text).toContain('Dashboards')
    expect(text).not.toContain('Usuários')
    expect(text).not.toContain('Chaves de API')
    expect(text).not.toContain('Servidor MCP')
  })

  it('exibe a administração para o perfil admin', async () => {
    const { wrapper } = await mountView(AppLayout, { role: 'admin' })

    const text = wrapper.text()
    expect(text).toContain('Usuários')
    expect(text).toContain('Chaves de API')
    expect(text).toContain('Relatórios Power BI')
    expect(text).toContain('Servidor MCP')
  })

  it('recolhe o menu em telas de desktop', async () => {
    const { wrapper } = await mountView(AppLayout, { role: 'admin' })
    const toggle = wrapper.find('[aria-label="Recolher menu"]')

    expect(toggle.exists()).toBe(true)
    await toggle.trigger('click')

    expect(wrapper.find('.sidebar').classes()).toContain('collapsed')
  })

  it('mostra o perfil do usuário no rodapé', async () => {
    const { wrapper } = await mountView(AppLayout, { role: 'analista_manutencao' })

    expect(wrapper.find('.user-chip').text()).toContain('analista_manutencao')
  })
})
