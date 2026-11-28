import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import ReportsView from '@/views/ReportsView.vue'
import type { PowerBiReport } from '@/types/models'

const embed = vi.fn()

vi.mock('@/api/powerbi', () => ({
  listReports: vi.fn(),
  embedToken: vi.fn(),
}))

vi.mock('powerbi-client', () => ({
  service: { embed: (...args: unknown[]) => embed(...args) },
  models: { TokenType: { Embed: 1 }, BackgroundType: { Transparent: 0 } },
}))

import { embedToken, listReports } from '@/api/powerbi'

const report: PowerBiReport = {
  id: 1,
  name: 'Manutenção mensal',
  workspace_id: 'ws-1',
  report_id: 'rp-1',
  allowed_roles: [],
  is_active: true,
}

function mountView() {
  return mount(ReportsView, {
    global: { plugins: [PrimeVue, ToastService] },
    attachTo: document.body,
  })
}

describe('ReportsView', () => {
  it('incorpora o primeiro relatório autorizado', async () => {
    vi.mocked(listReports).mockResolvedValue({ count: 1, results: [report] })
    vi.mocked(embedToken).mockResolvedValue({
      embed_url: 'https://app.powerbi.com/reportEmbed?reportId=rp-1',
      embed_token: 'token',
      expiration: '2030-01-01T00:00:00Z',
      report_id: 'rp-1',
      workspace_id: 'ws-1',
    })

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.text()).toContain('Manutenção mensal')
    expect(embed).toHaveBeenCalled()
    const [element, config] = embed.mock.calls[0] as [HTMLElement, Record<string, unknown>]
    expect(element).toBeInstanceOf(HTMLElement)
    expect(config.accessToken).toBe('token')
    expect(config.tokenType).toBe(1)
  })

  it('mostra mensagem quando o perfil não tem acesso', async () => {
    vi.mocked(listReports).mockResolvedValue({ count: 1, results: [report] })
    vi.mocked(embedToken).mockRejectedValue({ response: { status: 403 } })

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.text()).toContain('Seu perfil não tem acesso')
  })

  it('mostra estado vazio sem relatórios', async () => {
    vi.mocked(listReports).mockResolvedValue({ count: 0, results: [] })
    vi.mocked(embedToken).mockReset()

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.text()).toContain('Nenhum relatório disponível')
    expect(embedToken).not.toHaveBeenCalled()
  })
})
