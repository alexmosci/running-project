import { activeModel, type Performance } from './model.ts'
import { meters } from './units.ts'
import { readTime } from './stopwatch.ts'

export type Row = {id:number; distance:string; time:string}
export const required = Math.max(2,activeModel.minimumPerformances)

export function rows(...values:string[]):Row[] {
  return Array.from({length:Math.max(required,values.length/2)},(_,id)=>({
    id,distance:values[id*2]??'',time:values[id*2+1]??''
  }))
}

export function addRace(list:Row[]) {
  return [...list,{id:list[list.length-1].id+1,distance:'',time:''}]
}
export function removeRace(list:Row[],index:number) {
  return index<required ? list : list.filter((_,i)=>i!==index)
}

// Never let an optional entry substitute for an unfinished required race.
export function performances(list:Row[],model=activeModel): Performance[] {
  const result: Performance[]=[]
  for(const [i,row] of list.entries()){
    const distance=meters(row.distance), time=readTime(row.time)
    if(distance && model.supports(distance) && time) result.push({distance,time})
    else if(i<model.minimumPerformances) return []
  }
  return result
}
