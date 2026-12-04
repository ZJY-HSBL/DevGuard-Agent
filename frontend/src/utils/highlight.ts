export interface CodeToken { text: string; kind: 'plain' | 'keyword' | 'string' | 'number' | 'comment' }
const keywords = new Set('and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield'.split(' '))
/** Lightweight, escaped text tokens. No HTML injection or source execution. */
export function highlightPython(line:string):CodeToken[]{
  const pattern=/#.*$|(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z_0-9]*\b/g
  const out:CodeToken[]=[];let end=0
  for(const m of line.matchAll(pattern)){const i=m.index??0,t=m[0];if(i>end)out.push({text:line.slice(end,i),kind:'plain'});out.push({text:t,kind:t.startsWith('#')?'comment':t.startsWith('"')||t.startsWith("'")?'string':/^\d/.test(t)?'number':keywords.has(t)?'keyword':'plain'});end=i+t.length}
  if(end<line.length)out.push({text:line.slice(end),kind:'plain'});return out
}
