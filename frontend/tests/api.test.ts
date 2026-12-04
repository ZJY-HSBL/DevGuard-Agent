import { describe, it, expect, vi, beforeEach } from 'vitest'
import { api } from '../src/api'

describe('API client', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })

  it('health returns typed payload', async () => {
    const payload = { status: 'ok', version: '0.1.0', mode: 'mock', docker_available: true, database_ok: true }
    ;(fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true, json: async () => payload,
    })
    const result = await api.health()
    expect(result.mode).toBe('mock')
    expect(fetch).toHaveBeenCalledWith('/api/v1/health', expect.anything())
  })

  it('throws on non-ok response', async () => {
    ;(fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: false, status: 400, text: async () => 'bad request',
    })
    await expect(api.listRepositories()).rejects.toThrow('API 400')
  })

  it('createTask posts JSON body', async () => {
    ;(fetch as ReturnType<typeof vi.fn>).mockResolvedValue({
      ok: true, json: async () => ({ id: 't1' }),
    })
    await api.createTask({ repository_id: 'r1', goal: 'test goal' })
    const call = (fetch as ReturnType<typeof vi.fn>).mock.calls[0]
    expect(call[1].method).toBe('POST')
    expect(JSON.parse(call[1].body)).toEqual({ repository_id: 'r1', goal: 'test goal' })
  })
})
