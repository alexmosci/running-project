import { useEffect, useState } from 'react'
import {createRoot} from 'react-dom/client'
import Calculator, {Relay} from './Calculator'
import './style.css'

const name = document.title
const links = {'#/':'Calculator','#/dmr':'DMR Calculator','#/methodology':'Methodology','#/about':'About'}
const route = () => Object.hasOwn(links, location.hash)?location.hash as keyof typeof links:'#/'

function Theme(){
  const media=window.matchMedia('(prefers-color-scheme: dark)')
  const [dark,setDark]=useState(()=>document.documentElement.dataset.theme?
    document.documentElement.dataset.theme==='dark':media.matches)
  useEffect(()=>{
    const change=()=>{if(!document.documentElement.dataset.theme)setDark(media.matches)}
    media.addEventListener('change',change)
    return ()=>media.removeEventListener('change',change)
  },[])
  return <button className="theme" role="switch" aria-label="Dark mode" aria-checked={dark} onClick={()=>{
    const next=dark?'light':'dark'
    document.documentElement.dataset.theme=next
    setDark(!dark)
    try{localStorage.setItem('appearance',next)}catch{/* session only */}
  }}>
    <span aria-hidden="true">
      <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>
      <svg viewBox="0 0 24 24"><path d="M10 3.23a9 9 0 1 0 10.77 10.77A8 8 0 0 1 10 3.23Z"/></svg>
    </span>
  </button>
}

function Article({about}:{about:boolean}){
  return <main className="article">
    {about?<><h1>About</h1>
      <p>How much can two race results tell us about a third distance? That question brought us together to build {name}.</p>
      <h2>Our collaboration</h2>
      <p>One of us leads the mathematical and statistical research. The other leads programming, data collection and the design of this calculator. We’re developing the research model separately from this prototype.</p>
      <h2>Your results stay here</h2>
      <p>Calculations happen in this browser. Your times stay in memory until you reset or reload the page. Only your appearance preference is saved on this device.</p></>:<>
      <h1>Methodology</h1>
      <p>This calculator uses a provisional two-point power law. The research model is under development, and we haven’t established how accurately this prototype predicts race times.</p>
      <h2>From two races to a curve</h2>
      <p>Use races run at similar fitness and effort. Let D₁ and D₂ be the shorter and longer distances in metres, and T₁ and T₂ their times in seconds.</p>
      <div className="formula"><div>k = ln(T₂ / T₁) / ln(D₂ / D₁)</div><div>T(D) = T₁ × (D / D₁)<sup>k</sup></div></div>
      <p>The curve passes through both results. Unlike a fixed-exponent Riegel calculation, this version computes the exponent k from your pair of times.</p>
      <h2>Reading the table</h2>
      <p>The first two performances anchor the curve. Any additional races stay available for editing and are excluded from this provisional calculation. Interpolation estimates times between them. Extrapolation extends the curve beyond them and becomes less reliable further away. Similar input distances amplify small timing differences.</p>
      <p>The calculation makes no adjustments for weather, terrain, tactics or training. Relay estimates also omit exchanges, rolling starts and runner preferences. Display precision is for reading the clock and says nothing about prediction accuracy.</p>
      <h2>Research and validation</h2>
      <p>The separate collection project has processed an NRCD release and a limited World Athletics pilot. This site uses none of those records. The research dataset’s minimum distance ratio of 1.5 does not apply here.</p>
      <p>Future validation should compare predictions with independent race results and established methods across distances. No accuracy or uncertainty estimates are available yet.</p>
    </>}
  </main>
}

function App(){
  const [page,setPage]=useState(route)
  useEffect(()=>{
    function navigate(){setPage(route());window.scrollTo(0,0)}
    window.addEventListener('hashchange',navigate)
    return ()=>window.removeEventListener('hashchange',navigate)
  },[])
  useEffect(()=>{document.title=links[page]+' · '+name},[page])
  return <>
    <header><div className="wrap">
      <a href="#/" className="brand">{name}</a>
      <nav aria-label="Main">{Object.entries(links).map(([href,label])=>
        <a key={href} href={href} aria-current={page===href?'page':undefined}>{label}</a>)}</nav>
      <Theme/>
    </div></header>
    <div className="wrap">
      <div hidden={page!=='#/'}><Calculator/></div>
      <div hidden={page!=='#/dmr'}><Relay/></div>
      {page!=='#/' && page!=='#/dmr' && <Article about={page==='#/about'}/>}
    </div>
  </>
}
createRoot(document.getElementById('root')!).render(<App/>)
