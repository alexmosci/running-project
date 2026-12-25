export const MILE = 1609.344
export const distances = [60, 100, 200, 300, 400, 500, 600, 800, 1000, 1500, 1600,
  MILE, 2000, 3000, 3200, 2*MILE, 5000, 10000]

export const common = distances.filter(d=>![60,300,500,600,2000].includes(d))

export function distanceLabel(m: number) {
  if (m === MILE) return '1 mile'
  if (m === 2*MILE) return '2 miles'
  return m.toLocaleString('en-US', {maximumFractionDigits: 6}) + ' m'
}

export function meters(input: string): number | null {
  const s = input.trim().toLowerCase()
  if (s === 'mile') return MILE
  const match = /^((?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d{1,6})?|\.\d{1,6})\s*(m|meters?|metres?|km|kilometres?|kilometers?|k|mi|miles?|yd|yards?)?$/.exec(s)
  if (!match) return null
  const unit = match[2] || 'm'
  const factor = unit.startsWith('k') ? 1000 : /^mi/.test(unit) ? MILE : unit.startsWith('y') ? .9144 : 1
  const result = Number(match[1].replaceAll(',', '')) * factor
  // Don't silently collapse distinct distances when formatting custom values.
  const rounded = Number(result.toFixed(6))
  return rounded > 0 && rounded <= 1e6 && Math.abs(result-rounded) < 1e-9 ? rounded : null
}

export function seconds(input: string): number | null {
  const s = input.trim().replace(',', '.')
  if (!/^(?:\d+:)?(?:\d+:)?\d+(?:\.\d{1,3})?$/.test(s)) return null
  const parts = s.split(':')
  if (parts.slice(1).some(v => !/^[0-5]\d(?:\.\d+)?$/.test(v))) return null
  const n = parts.reduce((sum, field) => sum * 60 + Number(field), 0)
  return n > 0 && n <= 86400 ? n : null
}

// Round the whole duration before splitting it so 59.999 carries into 1:00.
export function clock(n: number, precision = 2, alwaysMinutes = false) {
  const scale = 10**precision
  const ticks = Math.round((n + n * Number.EPSILON) * scale)
  if (!Number.isSafeInteger(ticks) || ticks <= 0 || n > 86400) return '—'
  const whole = Math.floor(ticks / scale)
  const hours = Math.floor(whole / 3600)
  const min = Math.floor(whole / 60) % 60
  const two = (i: number) => String(i).padStart(2,'0')
  const lead = hours ? hours+':'+two(min)+':' : min || alwaysMinutes ? min+':' : ''
  const fraction = precision ? '.' + String(ticks % scale).padStart(precision,'0') : ''
  return lead + (lead ? two(whole%60) : whole%60) + fraction
}

export function paces(time: number, distance: number) {
  const split = time / distance
  return [clock(split*1000,0,true), clock(split*MILE,0,true), clock(split*400,1)]
}
