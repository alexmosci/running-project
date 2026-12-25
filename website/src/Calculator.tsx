import { useEffect, useState } from 'react'
import { Distance, Time } from './Inputs'
import { meters, clock, distanceLabel, common } from './units.ts'
import { readTime } from './stopwatch.ts'
import { estimate, equivalents, activeModel } from './model.ts'
import { addRace, removeRace, required, rows, performances, type Row } from './races.ts'
import { legs, optimize } from './dmr.ts'

function distanceError(input:string) {
  if(!input) return
  const d=meters(input)
  if(!d) return 'Try 1500 m, 5 km or 1 mile.'
  if(!activeModel.supports(d)) return 'Unsupported distance.'
}

function useDelayed(text:string) {
  const [value,setValue]=useState('')
  useEffect(()=>{
    const timer=setTimeout(()=>setValue(text),700)
    return ()=>clearTimeout(timer)
  },[text])
  return value===text ? value : ''
}

function Track(){
  return <svg className="track" viewBox="0 0 580 240" preserveAspectRatio="xMaxYMin slice" aria-hidden="true">
    {Array.from({length:9},(_,i)=><path key={i} transform={'translate(0 '+i*18+')'}
      d="M 120 285 L 335 70 Q 430 -25 554 -25 H 605"/>)}
  </svg>
}

function Controls({example,load}:{example:boolean;load:(sample:boolean)=>void}) {
  return <div className="actions">
    <button onClick={()=>load(true)}>{example?'Reload example':'Use example'}</button>
    <button onClick={()=>load(false)}>Reset</button>
  </div>
}

function Races({list,onChange,prefix=''}:{list:Row[];onChange:(list:Row[])=>void;prefix?:string}) {
  const extra=list.length>required
  return <div className="races">
    <div className="race labels"><span>Distance</span><span>Finish time</span></div>
    {list.map((row,i)=>{
      const label=prefix+'Race '+(i+1)
      const update=(patch:Partial<Row>)=>onChange(list.map(r=>r===row?{...row,...patch}:r))
      return <div className="race" key={row.id}>
        <Distance label={label+' distance'} value={row.distance} placeholder={i===0?'800 m':i===1?'3,000 m':'Metres'}
          error={distanceError(row.distance)} change={distance=>update({distance})}/>
        <Time label={label+' time'} value={row.time} placeholder="0:00.00"
          error={row.time && !readTime(row.time)?'Check time. Use digits or paste 2:05.30 (max two decimals).':undefined}
          change={time=>update({time})}/>
        {i>=required && <button className="remove" aria-label={'Remove '+label}
          onClick={()=>onChange(removeRace(list,i))}>×</button>}
      </div>
    })}
    <button className="add" aria-label={prefix+'Add race'} onClick={()=>onChange(addRace(list))}>+ Add race</button>
    {extra && !activeModel.supportsAdditional && <small>Only the first {required} races count in this model.</small>}
  </div>
}

function finish(time:number,recorded:boolean) {
  return clock(time,recorded || time<60?2:time<600?1:0)
}

function Readout({time,label,message}:{time:string;label:string;message:string}){
  const status=useDelayed([label,time,message].join(' '))
  return <>
    <div className={'readout '+(!time?'empty':time.length>=8?'long':'')} aria-hidden="true">{time || '–:––.––'}</div>
    <span className="sr" role="status">{status}</span>
    {message && <p className="notice">{message}</p>}
  </>
}

export default function Calculator(){
  const [list,setList]=useState(()=>rows())
  const [target,setTarget]=useState('5,000 m')
  const [example,setExample]=useState(false)
  const races=performances(list)
  const d=meters(target)
  const selected=d && activeModel.supports(d)?d:undefined
  const result=races.length && selected?estimate(races,selected):null
  const ok=result && !('error' in result)?result:null
  const time=ok?finish(ok.time,ok.type==='Recorded'):''
  const targetName=selected?distanceLabel(selected):''
  const message=useDelayed(result && 'error' in result?result.error:ok?.warnings.join(' ')||(races.length && !selected?'Choose a target distance.':''))
  const table=races.length?equivalents(races,selected):[...new Set([...common,...(selected?[selected]:[])])]
    .sort((a,b)=>a-b).map(distance=>({distance,result:null}))
  function selectTarget(distance:number){
    setTarget(distanceLabel(distance))
    const panel=document.getElementById('prediction')!
    if(panel.getBoundingClientRect().top<0) panel.scrollIntoView({block:'center'})
    panel.focus({preventScroll:true})
  }
  return <main>
    <div className="pair">
      <section className="inputs" aria-label="Race inputs">
        <div className="section-title">
          <h1>Your races</h1>
          <Controls example={example} load={sample=>{
            setExample(sample)
            setList(sample?rows('800 m','2:12.00','3,000 m','9:35.00'):rows())
            setTarget(sample?'1,500 m':'5,000 m')
          }}/>
        </div>
        <Races list={list} onChange={value=>{setList(value);setExample(false)}}/>
        <div className="target">
          <span>Target distance</span>
          <Distance label="Target distance" value={target} placeholder="Distance"
            change={setTarget} error={distanceError(target)}/>
        </div>
      </section>
      <div>
        <section className="board" id="prediction" tabIndex={-1} aria-label="Prediction">
          <Track/>
          <div className="board-top"><span>{example?'Example time':'Predicted time'}</span><strong>{targetName}</strong></div>
          <Readout time={time} label={targetName} message={message}/>
          <dl>{['Pace / km','Pace / mile','Avg. 400 m'].map((label,i)=><div key={label}>
            <dt>{label}</dt><dd className={ok && ok.paces[i].length>6?'compact':''}>{ok?ok.paces[i]:'–:––'}</dd>
          </div>)}</dl>
        </section>
      </div>
    </div>
    <section className="comparison">
      <h2>Equivalent times</h2>
      <table aria-label="Equivalent times">
        <thead><tr><th scope="col">Distance</th><th scope="col">Time</th></tr></thead>
        <tbody>{table.map(({distance,result:r})=>
          <tr key={distance} className={selected===distance?'selected':''}>
            <th scope="row"><button onClick={()=>selectTarget(distance)} aria-pressed={selected===distance}
              aria-label={'Set target to '+distanceLabel(distance)}>{distanceLabel(distance)}</button></th>
            <td>{r && !('error' in r)?finish(r.time,r.type==='Recorded'):'—'}</td>
          </tr>)}</tbody>
      </table>
    </section>
  </main>
}

const samples=[
  ['800 m','2:01.80','1,500 m','4:02.40'],
  ['400 m','51.20','800 m','2:05.00'],
  ['400 m','53.80','800 m','1:56.20'],
  ['800 m','2:03.20','1,500 m','3:59.00']
]
const runnerName=(i:number)=>'Runner '+(i+1)
const teamRows=(sample:boolean)=>samples.map(pair=>sample?rows(...pair):rows())

export function Relay(){
  const [team,setTeam]=useState(()=>teamRows(false))
  const [names,setNames]=useState(()=>samples.map((_,i)=>runnerName(i)))
  const [example,setExample]=useState(false)
  const runners=team.map(list=>performances(list))
  const result=runners.every(r=>r.length)?optimize(runners):null
  const time=result?.total?clock(result.total):''
  const message=useDelayed(result?.error||result?.warnings?.join(' ')||(!result?'Complete two races for each runner.':''))
  const name=(i:number)=>names[i].trim()||runnerName(i)
  return <main className="relay">
    <div className="section-title">
      <h1>Distance medley relay</h1>
      <Controls example={example} load={sample=>{
        setExample(sample)
        setTeam(teamRows(sample))
        setNames(samples.map((_,i)=>runnerName(i)))
      }}/>
    </div>
    <div className="relay-layout">
      <div className="team">
        {team.map((list,i)=><section key={i} aria-label={runnerName(i)}>
          <input className="name" aria-label={runnerName(i)+' name'} placeholder={runnerName(i)} value={names[i]}
            onFocus={e=>e.target.select()} onChange={e=>setNames(names.map((n,j)=>i===j?e.target.value:n))}/>
          <Races list={list} prefix={runnerName(i)+' '} onChange={value=>{
            setTeam(team.map((old,j)=>i===j?value:old))
            setExample(false)
          }}/>
        </section>)}
      </div>
      <section className="board" aria-label="Recommended lineup">
        <Track/>
        <div className="board-top">{example?'Example relay time':'Predicted relay time'}</div>
        <Readout label="Relay total" time={time} message={message}/>
        <table aria-label="Recommended lineup">
          <thead><tr><th>Leg</th><th>Runner</th><th>Time</th></tr></thead>
          <tbody>{legs.map((leg,i)=>{
            const line=result?.lineup?.[i]
            return <tr key={leg}><th scope="row">{distanceLabel(leg)}</th>
              <td>{line?name(line.runner):'—'}</td><td>{line?clock(line.time):'—'}</td></tr>
          })}</tbody>
        </table>
      </section>
    </div>
    <section className="explain">
      <h2>How the lineup is chosen</h2>
      <p>We use each runner’s first two races to estimate their time for each leg, then compare all 24 lineups and show the fastest predicted total.</p>
    </section>
  </main>
}
