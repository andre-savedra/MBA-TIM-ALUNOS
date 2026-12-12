import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises } from '@vue/test-utils'

import ReportsView from '@/views/ReportsView.vue'
import ReportEmbedView from '@/views/ReportEmbedView.vue'
import { mountView } from '../helpers'

const mocks = vi.hoisted(() => ({
  listReports: vi.fn(),
  getReport: vi.fn(),
  getEmbedToken: vi.fn(),
  embed: vi.fn((_container: unknown, _config: unknown) => ({ reset: vi.fn() })),
}))

vi.mock('@/api/integrations', () => ({
  listReports: () => mocks.listReports(),
  getReport: (...args: unknown[]) => mocks.getReport(...args),
  getEmbedToken: (...args: unknown[]) => mocks.getEmbedToken(...args),
}))

vi.mock('powerbi-client', () => ({
  service: {
    Service: class {
      embed = mocks.embed
    },
  },
  factories: { hpmFactory: {}, wpmpFactory: {}, routerFactory: {} },
  models: {
    TokenType: { Embed: 'Embed' },
    BackgroundType: { Transparent: 'Transparent' },
  },
}))

const report = {
  id: 'report-1',
  name: 'Indicadores de Manutenção',
  workspace_id: 'workspace-1',
  report_id: 'powerbi-report-1',
  authorized_roles: ['admin', 'analista_manutencao'],
  is_active: true,
  created_at: '2026-01-01T10:00:00-03:00',
  updated_at: '2026-01-01T10:00:00-03:00',
}

describe('Relatórios Power BI', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.listReports.mockResolvedValue([report])
    mocks.getReport.mockResolvedValue(report)
    mocks.getEmbedToken.mockResolvedValue({
      status: 200,
      data: {
        embed_url: 'https://app.powerbi.com/reportEmbed?reportId=powerbi-report-1',
        embed_token: 'embed-token',
        expiration: '2099-01-01T00:00:00Z',
      },
    })
  })

  it('lista os relatórios autorizados e navega para a incorporação', async () => {
    const { wrapper, router } = await mountView(ReportsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Indicadores de Manutenção')
    await wrapper.find('[data-test="report-card"]').trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('report-embed')
    expect(router.currentRoute.value.params.id).toBe('report-1')
  })

  it('exibe estado vazio quando não há relatórios', async () => {
    mocks.listReports.mockResolvedValue([])
    const { wrapper } = await mountView(ReportsView)
    await flushPromises()

    expect(wrapper.text()).toContain('Nenhum relatório autorizado')
  })

  it('incorpora o relatório com o token gerado no backend', async () => {
    const { wrapper } = await mountView(ReportEmbedView, { route: '/reports/report-1' })
    await flushPromises()

    expect(mocks.embed).toHaveBeenCalledTimes(1)
    expect(mocks.embed.mock.calls[0][1]).toMatchObject({
      type: 'report',
      id: 'powerbi-report-1',
      accessToken: 'embed-token',
      tokenType: 'Embed',
    })
    expect(wrapper.find('[data-test="report-frame"]').exists()).toBe(true)
  })

  it('informa indisponibilidade de configuração', async () => {
    mocks.getEmbedToken.mockResolvedValue({ status: 503, data: {} })
    const { wrapper } = await mountView(ReportEmbedView, { route: '/reports/report-1' })
    await flushPromises()

    expect(wrapper.text()).toContain('não está configurada')
  })

  it('oferece link direto quando o Power BI retorna erro', async () => {
    mocks.getEmbedToken.mockResolvedValue({
      status: 502,
      data: { detail: 'Relatório indisponível no momento.', embed_url: 'https://app.powerbi.com/x' },
    })
    const { wrapper } = await mountView(ReportEmbedView, { route: '/reports/report-1' })
    await flushPromises()

    expect(wrapper.text()).toContain('Relatório indisponível')
    expect(wrapper.text()).toContain('Abrir no Power BI')
  })

  it('nega acesso quando o perfil perde permissão', async () => {
    mocks.getEmbedToken.mockResolvedValue({ status: 403, data: {} })
    const { wrapper } = await mountView(ReportEmbedView, { route: '/reports/report-1' })
    await flushPromises()

    expect(wrapper.text()).toContain('perdeu acesso')
  })
})
