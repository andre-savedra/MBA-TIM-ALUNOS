import { beforeAll, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import PrimeVue from 'primevue/config'
import ToastService from 'primevue/toastservice'

import AssetDetailView from '@/views/AssetDetailView.vue'
import { useAuthStore } from '@/stores/auth'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), back: vi.fn() }),
}))

vi.mock('@/api/inventory', () => ({
  getAsset: vi.fn(),
  uploadAssetPhoto: vi.fn(),
  deleteAssetPhoto: vi.fn(),
}))

vi.mock('@/api/telemetry', () => ({
  listSources: vi.fn(),
  series: vi.fn(),
  exportTelemetry: vi.fn(),
}))

vi.mock('vue-chartjs', () => ({
  Line: { name: 'Line', template: '<div class="chart-stub" />' },
}))

import { getAsset, uploadAssetPhoto } from '@/api/inventory'
import { exportTelemetry, listSources, series } from '@/api/telemetry'

const asset = {
  id: 'asset-1',
  line: 'line-1',
  line_name: 'Linha A',
  department_name: 'Departamento A',
  plant_unit: 'unit-1',
  plant_unit_name: 'Unidade Fabril 1',
  parent: null,
  parent_name: null,
  name: 'Compressor principal',
  code: 'AT-1000',
  asset_type: 'Compressor',
  status: 'operando' as const,
  status_display: 'Operando',
  is_archived: false,
  photo_url: null,
  has_photo: false,
  depth: 1,
  path: '/asset-1/',
  full_path: 'Unidade Fabril 1 / Usinagem / Linha A / Compressor principal',
  children_count: 0,
  created_at: '2026-11-01T10:00:00-03:00',
  updated_at: '2026-11-01T10:00:00-03:00',
}

const source = {
  id: 7,
  asset: 'asset-1',
  asset_name: 'Compressor principal',
  asset_code: 'AT-1000',
  line_name: 'Linha A',
  plant_unit_name: 'Unidade Fabril 1',
  topic: 'cmms/uf1/usi/lm1/at-1000',
  variables: ['temperatura'],
  is_active: true,
  offline_after_seconds: 300,
  last_message_at: '2026-11-28T10:00:00-03:00',
  is_offline: false,
  communication_status: 'conectado',
  created_at: '2026-11-01T10:00:00-03:00',
}

const seriesResponse = {
  variable: 'temperatura',
  numeric_variables: ['temperatura', 'vibracao'],
  points: [
    { timestamp: '2026-11-28T09:00:00-03:00', value: 62.5 },
    { timestamp: '2026-11-28T10:00:00-03:00', value: null },
  ],
}

let pinia: Pinia

function mountView() {
  return mount(AssetDetailView, {
    props: { id: 'asset-1' },
    global: { plugins: [PrimeVue, ToastService, pinia] },
    attachTo: document.body,
  })
}

describe('AssetDetailView', () => {
  beforeAll(() => {
    pinia = createPinia()
    setActivePinia(pinia)
    const auth = useAuthStore()
    auth.user = {
      id: 2,
      email: 'analista@cmms.test',
      first_name: 'Ana',
      last_name: 'Analista',
      full_name: 'Ana Analista',
      role: 'analista_manutencao',
      is_active: true,
      capabilities: ['inventory.view', 'inventory.manage', 'telemetry.view'],
    }
    URL.createObjectURL = vi.fn(() => 'blob:fake')
    URL.revokeObjectURL = vi.fn()
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  })

  it('mostra o ativo, a foto e o aviso sem fonte IIoT', async () => {
    vi.mocked(getAsset).mockResolvedValue(asset)
    vi.mocked(listSources).mockResolvedValue({ count: 0, results: [] })

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.text()).toContain('Compressor principal')
    expect(wrapper.text()).toContain('AT-1000')
    expect(wrapper.text()).toContain('Nenhuma foto cadastrada')
    expect(wrapper.text()).toContain('Nenhuma fonte IIoT configurada')
    expect(wrapper.text()).toContain('Adicionar foto')
  })

  it('carrega a série do período e permite trocar a variável', async () => {
    vi.mocked(getAsset).mockResolvedValue(asset)
    vi.mocked(listSources).mockResolvedValue({ count: 1, results: [source] })
    vi.mocked(series).mockResolvedValue(seriesResponse)

    const wrapper = mountView()
    await flushPromises()

    expect(wrapper.find('.chart-stub').exists()).toBe(true)
    expect(wrapper.text()).toContain('cmms/uf1/usi/lm1/at-1000')

    const params = vi.mocked(series).mock.calls[0]?.[1]
    expect(params?.start).toBeTruthy()
    expect(params?.end).toBeTruthy()
    expect(params?.variable).toBe('temperatura')

    const select = wrapper.findComponent({ name: 'Select' })
    expect(select.exists()).toBe(true)
  })

  it('exporta o JSON do período selecionado', async () => {
    vi.mocked(getAsset).mockResolvedValue(asset)
    vi.mocked(listSources).mockResolvedValue({ count: 1, results: [source] })
    vi.mocked(series).mockResolvedValue(seriesResponse)
    vi.mocked(exportTelemetry).mockResolvedValue(new Blob(['{}'], { type: 'application/json' }))

    const wrapper = mountView()
    await flushPromises()

    const button = wrapper.findAll('button').find((item) => item.text().includes('Exportar JSON'))
    expect(button).toBeTruthy()
    await button?.trigger('click')
    await flushPromises()

    expect(exportTelemetry).toHaveBeenCalledWith(
      7,
      expect.objectContaining({ start: expect.any(String), end: expect.any(String) }),
    )
  })

  it('envia a foto do ativo', async () => {
    vi.mocked(getAsset).mockResolvedValue(asset)
    vi.mocked(listSources).mockResolvedValue({ count: 0, results: [] })
    vi.mocked(uploadAssetPhoto).mockResolvedValue({ ...asset, has_photo: true, photo_url: '/media/foto.png' })

    const wrapper = mountView()
    await flushPromises()

    const input = wrapper.get('input[type="file"]')
    const file = new File(['x'], 'foto.png', { type: 'image/png' })
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    await flushPromises()

    expect(uploadAssetPhoto).toHaveBeenCalledWith('asset-1', file)
  })
})
