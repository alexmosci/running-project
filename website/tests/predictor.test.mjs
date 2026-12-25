import test from 'node:test'
import assert from 'node:assert/strict'
import {meters, seconds, distanceLabel, common, distances, clock, paces} from '../src/units.ts'
import {estimate, equivalents, powerLaw} from '../src/model.ts'

const race = (distance,time) => ({distance,time})
const a=race(400,60), b=race(1600,264)
test('standard labels round-trip in numeric order',()=>{
  assert.equal(distances.length,18)
  assert.deepEqual(distances,distances.toSorted((x,y)=>x-y))
  for(const d of distances) assert.equal(meters(distanceLabel(d)),d)
})
test('mile and metric races remain distinct',()=>{
  assert.deepEqual(['1600','mile','3200m','2 miles'].map(meters),[1600,1609.344,3200,3218.688])
})
test('custom distances and explicit units',()=>{
  assert.deepEqual([' 3.25 km','10,000 m','5K','1.5mi','100 yd','.8 kilometres'].map(meters),
    [3250,10000,5000,2414.016,91.44,800])
})
test('reject ambiguous or invalid distances',()=>{
  for(const x of ['','-4','0','1e5','2,5km','100 feet','Infinity','1.2.3','1001km'])assert.equal(meters(x),null)
})
test('time entry uses plain seconds or explicit clock fields',()=>{
  assert.deepEqual(['52.35','2:00.00','4:32.15','14:35','1:05:30','1234','9,953','60:00','24:00:00'].map(seconds),
    [52.35,120,272.15,875,3930,1234,9.953,3600,86400])
})
test('invalid, incomplete and out-of-range clocks',()=>{
  for(const x of ['','0','-1','1:','2:5','2:60','1:60:00','1:01:99','24:00:01','1.','3.2222','NaN','Infinity','9'.repeat(400)])assert.equal(seconds(x),null)
})
test('rounding carries and decimal precision',()=>{
  assert.deepEqual([clock(9.995),clock(59.999),clock(3599.999),clock(3930,0),clock(9.953,3),clock(.01)],
    ['10.00','1:00.00','1:00:00.00','1:05:30','9.953','0.01'])
  for(const n of [0,-1,NaN,Infinity,86401]) assert.equal(clock(n),'—')
})
test('even 400 m splits convert to kilometre and mile paces',()=>{
  assert.deepEqual(paces(1200,5000),['4:00','6:26','1:36.0'])
})
test('both recorded anchors reproduced exactly',()=>{
  for(const r of [a,b]){
    const result=estimate([a,b],r.distance)
    assert.equal(result.type,'Recorded')
    assert.equal(result.time,r.time)
  }
})
test('geometric midpoint and reversed input order',()=>{
  const result=estimate([a,b],800)
  assert.equal(result.type,'Interpolated')
  assert.ok(Math.abs(result.time-Math.sqrt(60*264))<1e-10)
  assert.deepEqual(estimate([b,a],800),result)
})
test('example agrees with independent decimal calculation',()=>{
  assert.ok(Math.abs(estimate([race(800,132),race(3000,575)],1500).time-265.77742595023044)<1e-10)
})
test('extrapolation in either direction and distance warnings',()=>{
  for(const [d,t] of [[6400,1161.6],[100,60/4.4]]){
    const result=estimate([a,b],d)
    assert.equal(result.type,'Extrapolated')
    assert.ok(Math.abs(result.time-t)<1e-10)
    assert.ok(result.warnings.length)
  }
})
test('close races allowed with caution, no dataset ratio restriction',()=>{
  assert.ok(estimate([b,race(1609.344,266)],1605).warnings.length)
  assert.ok(estimate([b,race(2000,340)],1800).time)
})
test('invalid anchors, unsupported targets and overflow fail safely',()=>{
  for(const n of [0,-1,NaN,Infinity,1e30]){
    assert.ok(estimate([a,b],n).error)
    assert.ok(estimate([race(n,60),b],800).error)
    assert.ok(estimate([a,race(1600,n)],800).error)
  }
  for(const r of [race(400,64),race(800,59),race(800,60),race(400.000001,1000)])
    assert.ok(estimate([a,r],800).error)
  assert.ok(estimate([a,race(400.000001,1000)],1).error)
})
test('custom distances sorted and deduplicated with recorded rows',()=>{
  const rows=equivalents([race(350,49),b],1750)
  assert.equal(rows.length,15)
  assert.equal(rows.filter(row=>row.result.type==='Recorded').length,2)
  assert.deepEqual(rows.map(row=>row.distance),[...common,350,1750].sort((x,y)=>x-y))
})
test('replaceable prediction and distance support',()=>{
  const model={...powerLaw,supports:d=>[400,800,1600].includes(d),predict:()=>({time:121,warnings:[]})}
  assert.deepEqual(equivalents([a,b],800,model).map(row=>row.result.time),[121,121,121])
})
