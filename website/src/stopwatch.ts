import { clock, seconds } from './units.ts'

// Keep decimal places aligned as digits shift. Invalid fields stay editable.
export function stopwatch(digits:string) {
  if (!digits) return ''
  const raw = digits.replace(/^0+(?=\d)/,'').padStart(3,'0')
  if (raw.length>8) return raw
  const whole = raw.slice(0,-2).replace(/\B(?=(\d{2})+$)/g,':')
  return whole+'.'+raw.slice(-2)
}

export function readTime(value:string) {
  if (!/^(?:\d{1,2}:)?(?:[0-5]?\d:)?[0-5]?\d\.\d{2}$/.test(value)) return null
  if (value.split(':').length===2 && Number(value.split(':')[0])>=60) return null
  return seconds(value)
}

export function pastedTime(input:string) {
  const text=input.trim()
  if (/^\d+$/.test(text)) return stopwatch(text)
  const time=seconds(text)
  return time && !/[.,]\d{3}$/.test(text) ? clock(time) : text
}

export function editTime(previous:string, next:string, caret:number, kind:string) {
  const digits=(s:string)=>s.replace(/\D/g,'')
  let left=digits(next.slice(0,caret)), right=digits(next.slice(caret))
  if (kind.startsWith('delete') && digits(next)===digits(previous)) {
    if (kind.endsWith('Backward')) left=left.slice(0,-1)
    else right=right.slice(1)
  }
  let raw=left+right
  if (kind.startsWith('delete') && /^0*$/.test(raw)) raw=''
  const value=stopwatch(raw)
  if (value===next) return {value,cursor:caret}
  let cursor=value.length
  for (let n=right.length; n && cursor; ) {
    if (/\d/.test(value[--cursor])) n--
  }
  return {value,cursor}
}
