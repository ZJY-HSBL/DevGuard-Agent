export type DiffKind='hunk'|'add'|'del'|'context'|'meta'
export interface DiffRow {left:string;right:string;leftKind:DiffKind;rightKind:DiffKind;leftNo:number|null;rightNo:number|null}
export function splitDiff(diff:string):DiffRow[]{
  const rows:DiffRow[]=[];let oldNo:number|null=null,newNo:number|null=null;let removed:{text:string;n:number|null}[]=[],added:{text:string;n:number|null}[]=[]
  function flush(){for(let i=0;i<Math.max(removed.length,added.length);i++){const a=removed[i],b=added[i];rows.push({left:a?.text??'',right:b?.text??'',leftKind:a?'del':'meta',rightKind:b?'add':'meta',leftNo:a?.n??null,rightNo:b?.n??null})}removed=[];added=[]}
  for(const line of diff.split('\n')){
    const h=line.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/)
    if(h){flush();oldNo=Number(h[1]);newNo=Number(h[2]);rows.push({left:line,right:line,leftKind:'hunk',rightKind:'hunk',leftNo:null,rightNo:null});continue}
    if(line.startsWith('--- ')||line.startsWith('+++ ')||line.startsWith('diff ')||line.startsWith('index ')){flush();rows.push({left:line,right:line,leftKind:'meta',rightKind:'meta',leftNo:null,rightNo:null});continue}
    if(line.startsWith('-')){removed.push({text:line.slice(1),n:oldNo});if(oldNo!==null)oldNo++;continue}
    if(line.startsWith('+')){added.push({text:line.slice(1),n:newNo});if(newNo!==null)newNo++;continue}
    flush();if(line.startsWith(' ')){rows.push({left:line.slice(1),right:line.slice(1),leftKind:'context',rightKind:'context',leftNo:oldNo,rightNo:newNo});if(oldNo!==null)oldNo++;if(newNo!==null)newNo++}else if(line){rows.push({left:line,right:line,leftKind:'meta',rightKind:'meta',leftNo:null,rightNo:null})}
  }flush();return rows
}
