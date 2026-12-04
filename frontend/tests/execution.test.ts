import {describe,it,expect} from 'vitest'
import {observedVisits,observedTransitions} from '../src/utils/execution'
import type {AgentEvent} from '../src/types'
const e=(sequence:number,node:string,event_type='node_completed'):AgentEvent=>({event_id:'t-'+sequence,sequence,task_id:'t',timestamp:'',event_type,node,tool:'',status:'ok',duration_ms:0,payload:{}})
describe('observed execution path',()=>{
 it('does not invent visits or collapse recovery loops',()=>{const events=[e(4,'verify_patch'),e(1,'verify_patch'),e(2,'recover_from_failure'),e(3,'execute_tool','tool_completed'),e(2,'recover_from_failure')];expect(observedVisits(events).map(x=>x.sequence)).toEqual([1,2,4]);expect(observedTransitions(events).map(x=>[x.from,x.to])).toEqual([['verify_patch','recover_from_failure'],['recover_from_failure','verify_patch']])})
 it('has no graph before node evidence arrives',()=>expect(observedVisits([e(1,'','task_started')])).toEqual([]))
})
