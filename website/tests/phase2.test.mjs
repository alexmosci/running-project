import test from 'node:test'
import assert from 'node:assert/strict'
import { stopwatch, editTime, pastedTime, readTime } from '../src/stopwatch.ts'
import { rows, performances, addRace, removeRace } from '../src/races.ts'
import { common, distances, MILE } from '../src/units.ts'
import { powerLaw, estimate, equivalents } from '../src/model.ts'
import { legs, assignments, optimize } from '../src/dmr.ts'

test('13 shared menu and table defaults, 18 searchable standards',()=>{
  assert.deepEqual(common,[100,200,400,800,1000,1500,1600,MILE,3000,3200,2*MILE,5000,10000])
  assert.equal(distances.length,18)
  assert.deepEqual(equivalents(pair,1500).map(row=>row.distance),common)
})
test('stopwatch examples including leading zeros',()=>{
  const digits=['','1','95','1052','5235','20000','42780','143500','1053045','000095']
  assert.deepEqual(digits.map(stopwatch),['','0.01','0.95','10.52','52.35','2:00.00','4:27.80','14:35.00','1:05:30.45','0.95'])
})
test('digit typing and backspacing across all separators',()=>{
  let value=''
  for(const digit of '1053045'){
    const edit=editTime(value,value+digit,value.length+1,'insertText')
    value=edit.value
    assert.equal(edit.cursor,value.length)
  }
  assert.equal(value,'1:05:30.45')
  for(const expected of ['10:53.04','1:05.30','10.53','1.05','0.10','0.01','']){
    value=editTime(value,value.slice(0,-1),value.length-1,'deleteContentBackward').value
    assert.equal(value,expected)
  }
})
test('replace, clear, edit middle and remove separator',()=>{
  assert.deepEqual(editTime('2:13.00','2:12.00',4,'insertText'),{value:'2:12.00',cursor:4})
  assert.equal(editTime('2:13.00','',0,'deleteContentBackward').value,'')
  assert.equal(editTime('2:13.00','9',1,'insertText').value,'0.09')
  assert.equal(editTime('2:13.00','2:1300',4,'deleteContentBackward').value,'21.00')
  assert.equal(editTime('2:13.00','2:1300',4,'deleteContentForward').value,'21.30')
})
test('paste respects clock values and canonicalizes seconds',()=>{
  assert.deepEqual(['14:35','2:00.0','9,95','1:05:30','95','60.00','60:00'].map(pastedTime),
    ['14:35.00','2:00.00','9.95','1:05:30.00','0.95','1:00.00','1:00:00.00'])
})
test('invalid paste and impossible fields cannot feed a model',()=>{
  for(const bad of ['','0','-1','abc','1:60','2:60.00','1:60:00','24:00:00.01','1.999','1:2','2:'])
    assert.equal(readTime(pastedTime(bad)),null,bad)
  for(const bad of ['6000','16000','1600000','25000000']) assert.equal(readTime(stopwatch(bad)),null)
  assert.equal(readTime(stopwatch('24000000')),86400)
})

const base=rows('400','1:00.00','1600','4:24.00')
const extra=rows('400','1:00.00','1600','4:24.00','800','2:30.00')
const pair=performances(base)
const three=performances(extra)
const team=[0,1,2,3].map(i=>[{distance:400,time:50+i},{distance:1600,time:245+5*i}])
test('independent additions/removals preserve required rows and order',()=>{
  const lists=team.map((_,i)=>Array.from({length:i}).reduce(addRace,base))
  assert.deepEqual(lists.map(r=>r.length),[2,3,4,5])
  assert.deepEqual(removeRace(lists[3],3).map(r=>r.id),[0,1,2,4])
  assert.deepEqual(removeRace(lists[0],1),base)
  assert.equal(Array.from({length:150}).reduce(addRace,base).length,152)
})
test('no extra row can fill an incomplete required slot',()=>{
  assert.deepEqual(performances([{...base[0],time:''},...extra.slice(1)]),[])
  assert.deepEqual(performances(addRace(base)),pair)
  assert.equal(three.length,3)
})
test('every valid input reaches the model while provisional outputs stay fixed',()=>{
  let seen
  const spy={...powerLaw,predict:(r,d)=>{seen=r;return powerLaw.predict(r,d)}}
  assert.deepEqual(estimate(three,800,spy),estimate(pair,800))
  assert.deepEqual(seen,three)
  assert.deepEqual(equivalents(three),equivalents(pair))
  assert.deepEqual(optimize(team.map(r=>[...r,three[2]])),optimize(team))
})
test('future model can require three and use all performances on both pages',()=>{
  const lengths=[]
  const future={...powerLaw,minimumPerformances:3,supportsAdditional:true,
    predict:r=>{lengths.push(r.length);return {time:r.reduce((s,r)=>s+r.time,0),warnings:[]}}}
  assert.ok(estimate(pair,800,future).error)
  assert.equal(estimate(three,800,future).time,474)
  assert.equal(estimate([...three,pair[0]],800,future).time,534)
  lengths.length=0
  const runnerLists=[3,4,5,6].map(n=>Array(n).fill(pair[0]))
  assert.equal(optimize(runnerLists,future).total,1080)
  assert.deepEqual(lengths,[3,4,5,6].flatMap(n=>Array(4).fill(n)))
})
test('24 distinct bijections in fixed race order',()=>{
  assert.deepEqual(legs,[1200,400,800,1600])
  assert.equal(assignments.length,24)
  assert.equal(new Set(assignments.map(order=>order.join())).size,24)
  for(const order of assignments)assert.deepEqual(order.toSorted(),[0,1,2,3])
})
function matrixModel(matrix){
  return {...powerLaw,predict:(r,d)=>({time:matrix[r[0].time-50][legs.indexOf(d)],warnings:[]})}
}
test('unique fastest runner on every leg must be reserved for largest saving',()=>{
  // Runner zero wins all legs but saves 50 seconds on leg four and only one elsewhere.
  const matrix=[[180,50,110,240],[181,75,155,290],[230,51,155,290],[230,75,111,290]]
  const result=optimize(team,matrixModel(matrix))
  assert.deepEqual(result.lineup.map(x=>x.runner),[1,2,3,0])
  assert.deepEqual(result.lineup.map(x=>x.distance),legs)
  assert.equal(result.total,583)
})
test('every permutation wins when its four cells have unique minima',()=>{
  for(const order of assignments){
    const matrix=team.map((_,i)=>legs.map((d,j)=>d/8+(order[j]===i?0:10)))
    assert.deepEqual(optimize(team,matrixModel(matrix)).lineup.map(x=>x.runner),order)
  }
})
test('ties use lexicographic order and all 16 predictions are computed once',()=>{
  let calls=0
  const result=optimize(team,{...powerLaw,predict:()=>{calls++;return {time:100,warnings:[]}}})
  assert.equal(calls,16)
  assert.deepEqual(result.lineup.map(x=>x.runner),[0,1,2,3])
  assert.equal(result.total,400)
})
test('sub-hundredth differences decide lineup before rounding',()=>{
  const m=[[180.004,50.001,200,300],[180.001,50.004,200,300],[250,90,111.004,300],[250,90,200,240.004]]
  const result=optimize(team,matrixModel(m))
  assert.deepEqual(result.lineup.map(x=>x.runner),[1,0,2,3])
  assert.ok(Math.abs(result.total-581.010)<1e-10)
})
test('missing, unsupported, invalid and failed predictions never enter relay totals',()=>{
  assert.ok(optimize(team.slice(1)).error)
  assert.ok(optimize([[],...team.slice(1)]).error)
  assert.ok(optimize([[pair[0],pair[0]],...team.slice(1)]).error)
  assert.ok(optimize(team,{...powerLaw,supports:d=>d!==1200}).error)
  for(const bad of [NaN,Infinity,0,-1,86401])assert.ok(optimize(team,{...powerLaw,predict:()=>({time:bad,warnings:[]})}).error)
  assert.ok(optimize(team,{...powerLaw,predict:()=>({error:'unavailable'})}).error.includes('unavailable'))
})
test('reversed inputs and changed runner',()=>{
  assert.deepEqual(optimize(team.map(r=>r.toReversed())),optimize(team))
  const changed=[team[0].map(r=>({...r,time:r.time*1.1})),...team.slice(1)]
  assert.ok(optimize(changed).total>optimize(team).total)
})
test('relay example agrees with independent decimal enumeration',()=>{
  const inputs=[
    [800,121.8,1500,242.4],[400,51.2,800,125],
    [400,53.8,800,116.2],[800,123.2,1500,239]
  ].map(([d1,t1,d2,t2])=>[{distance:d1,time:t1},{distance:d2,time:t2}])
  const result=optimize(inputs)
  assert.deepEqual(result.lineup.map(leg=>leg.runner),[2,1,0,3])
  assert.ok(Math.abs(result.total-611.1448351780897)<1e-10)
})
