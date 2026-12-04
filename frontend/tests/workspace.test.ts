import { describe, it, expect, vi } from 'vitest'
import { highlightPython } from '../src/utils/highlight'
import { api, isTerminalEvent } from '../src/api'

describe('workspace', () => {
  it('preserves source text without HTML interpretation', () => {
    const line = 'return "<script>" # comment'
    const tokens = highlightPython(line)
    expect(tokens.map(t => t.text).join('')).toBe(line)
    expect(tokens.some(t => t.kind === 'keyword')).toBe(true)
    expect(tokens.some(t => t.kind === 'comment')).toBe(true)
  })
  it('encodes source paths and does not interpret them as query parameters', async () => {
    const f=vi.fn().mockResolvedValue({ok:true,json:async()=>({path:'x&y.py',content:'',line_count:0})})
    vi.stubGlobal('fetch',f)
    await api.repoFile('r1','x&y.py')
    expect(f).toHaveBeenCalledWith('/api/v1/repositories/r1/file?path=x%26y.py',expect.anything())
    vi.unstubAllGlobals()
  })
  it('treats review boundaries as a closed stream, not a running task',()=>{
    expect(isTerminalEvent('approval_required')).toBe(true)
    expect(isTerminalEvent('node_completed')).toBe(false)
  })
})

import {splitDiff} from '../src/utils/diff'
it('aligns removed and added lines with actual hunk line numbers',()=>{
  const rows=splitDiff('@@ -4,2 +4,3 @@\n context\n-old\n+new\n+extra')
  expect(rows[2]).toMatchObject({left:'old',right:'new',leftNo:5,rightNo:5})
  expect(rows[3]).toMatchObject({leftNo:null,rightNo:6})
})
