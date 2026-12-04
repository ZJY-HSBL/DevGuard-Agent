import type { AgentEvent } from '@/types'

/** Observed node completions only; repeated visits are preserved. */
export function observedVisits(events: AgentEvent[]) {
  return [...new Map(events.map(e=>[e.event_id,e])).values()]
    .filter(e=>e.event_type==='node_completed'&&Boolean(e.node))
    .sort((a,b)=>a.sequence-b.sequence)
}
export function observedTransitions(events: AgentEvent[]) {
  const visits=observedVisits(events)
  return visits.slice(1).map((to,i)=>({from:visits[i].node,to:to.node,sequence:to.sequence}))
}
