import { useState, useRef, useEffect, useLayoutEffect, useId } from 'react'
import { createPortal } from 'react-dom'
import { editTime, pastedTime } from "./stopwatch.ts"
import { common, distances, distanceLabel, meters } from './units.ts'

type Props = { label:string; value:string; change:(v:string)=>void; error?:string; placeholder:string }
function useFeedback(value:string) {
  const [edited,setEdited]=useState(false)
  const [ready,setReady]=useState(false)
  useEffect(()=>{
    const timer=setTimeout(()=>setReady(true),950)
    return ()=>clearTimeout(timer)
  },[value])
  return {show:edited && ready, input:()=>{setEdited(true);setReady(false)}, blur:()=>{setEdited(true);setReady(true)}}
}

export function Distance({value,change,label,error,placeholder}:Props) {
  const id=useId()
  const input=useRef<HTMLInputElement>(null)
  const menu=useRef<HTMLDivElement>(null)
  const [open,setOpen]=useState(false)
  const [filter,setFilter]=useState(false)
  const [cursor,setCursor]=useState(-1)
  const feedback=useFeedback(value)
  const warning=feedback.show ? error : undefined
  const q=value.toLowerCase().replace(/[, ]/g,'')
  const items=(filter && q ? distances : common).filter(d=>!filter || !q || meters(value)===d ||
    [distanceLabel(d),String(d),d/1000+'km'].some(s=>s.replace(/[, ]/g,'').includes(q)))
  function close(){setOpen(false);setCursor(-1);setFilter(false)}
  function choose(d:number) {
    change(distanceLabel(d))
    input.current?.focus({preventScroll:true})
    close()
  }
  useLayoutEffect(()=>{
    if(!open) return
    function position(){
      const el=menu.current
      const rect=input.current?.parentElement?.getBoundingClientRect()
      if(!rect || !el) return
      const viewport=window.visualViewport
      const top=viewport?.offsetTop ?? 0
      const bottom=top+(viewport?.height ?? window.innerHeight)
      const left=viewport?.offsetLeft ?? 0
      const width=Math.min(Math.max(rect.width,180),(viewport?.width ?? window.innerWidth)-20)
      if(rect.bottom<top || rect.top>bottom){el.style.visibility="hidden";return}
      const above=rect.top-top-8, below=bottom-rect.bottom-8
      const up=below<210 && above>below
      const height=Math.max(0,Math.min(up?above:below,265))
      Object.assign(el.style,{width:width+'px',maxHeight:height+'px',
        left:Math.max(left+10,Math.min(rect.left,left+(viewport?.width??window.innerWidth)-width-10))+'px',

        visibility:height<35?'hidden':'visible'})
      // Measure only after applying the viewport limit, especially when opening upwards.
      el.style.top=(up?rect.top-4-el.offsetHeight:rect.bottom+4)+'px'
    }
    function outside(event:Event){
      const node=event.target as Node
      if(!menu.current?.contains(node) && !input.current?.parentElement?.contains(node)) close()
    }
    position()
    const targets=[window,window.visualViewport]
    targets.forEach(t=>{t?.addEventListener('resize',position);t?.addEventListener('scroll',position)})
    document.addEventListener('pointerdown',outside)
    return ()=>{
      targets.forEach(t=>{t?.removeEventListener('resize',position);t?.removeEventListener('scroll',position)})
      document.removeEventListener('pointerdown',outside)
    }
  },[open,value,items.length,warning])
  useLayoutEffect(()=>{
    if(open && cursor>=0) menu.current?.children[cursor]?.scrollIntoView({block:'nearest'})
  },[cursor,open])
  return <div className="field">
    <div className="entry" data-error={!!warning}>
      <input ref={input} role="combobox" aria-label={label} aria-autocomplete="list"
        aria-expanded={open} aria-controls={open?id:undefined}
        aria-activedescendant={open && cursor>=0?id+cursor:undefined}
        aria-invalid={!!warning} aria-describedby={warning?id+'error':undefined}
        autoComplete="off" spellCheck={false} placeholder={placeholder} value={value}
        onFocus={e=>{
          e.target.select()
          const rect=e.target.getBoundingClientRect()
          if(rect.top<0 || rect.bottom>window.innerHeight)e.target.scrollIntoView({block:'center'})
          setOpen(true)
        }} onClick={()=>setOpen(true)}
        onBlur={()=>{close();feedback.blur()}}
        onChange={e=>{feedback.input();change(e.target.value);setOpen(true);setFilter(true);setCursor(-1)}}
        onKeyDown={e=>{
          if(e.key==='Escape'){close();return}
          if(e.key==='Enter'){e.preventDefault();if(open && items[cursor]) choose(items[cursor]);else close();return}
          if(e.key==='ArrowDown'||e.key==='ArrowUp'){
            e.preventDefault();setOpen(true)
            setCursor(items.length===0?-1:e.key==='ArrowDown'?Math.min(items.length-1,cursor+1):cursor<=0?items.length-1:cursor-1)
          }
        }}/>
      <button type="button" aria-label={'Toggle '+label+' options'} tabIndex={-1}
        onMouseDown={e=>e.preventDefault()} onClick={()=>{if(open)close();else{input.current?.focus();setOpen(true)}}}>
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="m3 6 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.6"/></svg>
      </button>
    </div>
    {warning && <small id={id+'error'}>{warning}</small>}
    {open && createPortal(<div className="options" role="listbox" aria-label={label} id={id} ref={menu}>
      {items.map((d,i)=><div role="option" aria-selected={i===cursor} id={id+i} key={d}
        onMouseDown={e=>e.preventDefault()} onClick={()=>choose(d)}>{distanceLabel(d)}</div>)}
      {!items.length && <div role="option" aria-disabled="true" aria-selected="false">{meters(value)?'Custom distance':'Type metres, km or miles'}</div>}
    </div>,document.body)}
  </div>
}

export function Time({value,change,label,error,placeholder}:Props) {
  const id=useId()
  const input=useRef<HTMLInputElement>(null)
  const feedback=useFeedback(value)
  const warning=feedback.show?error:undefined
  function commit(text:string, cursor=text.length) {
    feedback.input()
    change(text)
    requestAnimationFrame(()=>{
      const el=input.current
      if(el && el.value===text && document.activeElement===el) el.setSelectionRange(cursor,cursor)
    })
  }
  return <div className="field">
    <div className="entry time" data-error={!!warning}>
      <input aria-label={label} aria-description="Enter digits ending in hundredths, or paste a formatted time." aria-describedby={warning?id:undefined} aria-invalid={!!warning}
        className={value.length>=9?'extended':undefined} ref={input} inputMode="numeric" autoComplete="off" value={value} placeholder={placeholder}
        onPaste={e=>{e.preventDefault(); commit(pastedTime(e.clipboardData.getData('text/plain')))}}
        onChange={e=>{
          const el=e.target
          const event=e.nativeEvent as InputEvent
          if(event.inputType==='insertFromPaste') return commit(pastedTime(event.data??el.value))
          if(event.data && /\D/.test(event.data)) {
            if(event.data.length>1) commit(pastedTime(event.data))
            return
          }
          const edit=editTime(value,el.value,el.selectionStart??el.value.length,event.inputType||'')
          commit(edit.value,edit.cursor)
        }} onBlur={feedback.blur}/>
    </div>
    {warning && <small id={id}>{warning}</small>}
  </div>
}
