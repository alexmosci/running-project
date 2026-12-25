import { common, paces } from './units.ts'

export type Performance = { distance: number; time: number }
type Forecast = { time: number; warnings: string[]; interval?: [number,number] }
type ErrorResult = { error: string }
export interface PredictionModel {
  name: string
  supports: (meters: number) => boolean
  minimumPerformances: number
  supportsAdditional: boolean
  predict: (races: readonly Performance[], target: number) => Forecast | ErrorResult
}

const supports = (d: number) => Number.isFinite(d) && d >= 1 && d <= 1_000_000
export const powerLaw: PredictionModel = {
  name: 'Provisional power law',
  supports,
  minimumPerformances: 2,
  supportsAdditional: false,
  predict(races,target) {
    const [a,b] = races
    if (!a || !b) return {error:'Complete the first two races.'}
    if (![a.distance,b.distance,target].every(supports))
      return {error:'Use distances from 1 m to 1,000 km.'}
    if (![a.time,b.time].every(t => Number.isFinite(t) && t >= .01 && t <= 86400))
      return {error:'Use finishing times from 0.01 seconds to 24 hours.'}
    const [x,y] = a.distance < b.distance ? [a,b] : [b,a]
    if (x.distance === y.distance) return {error:'Choose two different race distances.'}
    if (y.time <= x.time) return {error:'Check your times. The longer race should take more time.'}
    const spread = Math.log1p((y.distance-x.distance)/x.distance)
    const k = Math.log1p((y.time-x.time)/x.time)/spread
    const time = target === x.distance ? x.time : target === y.distance ? y.time :
      x.time * Math.exp(k * Math.log(target/x.distance))
    if (!Number.isFinite(time) || time < .01 || time > 86400)
      return {error:'This estimate is outside the display range. Try a closer distance.'}
    const warnings: string[] = []
    if ([x,y,{distance:target,time}].some(r => r.distance/r.time > 12 || r.distance/r.time < 1))
      warnings.push('Unusual speed. Check the units and times.')
    if (spread < .05) warnings.push('Close distances make the estimate sensitive to small timing changes.')
    else if (k < 1) warnings.push('The longer race has a faster pace. Check that the efforts are comparable.')
    if (target < x.distance/2 || target > y.distance*2)
      warnings.push('Far outside your race range. Treat this estimate with extra caution.')
    return {time, warnings}
  }
}

export const activeModel = powerLaw

export function used(races: readonly Performance[], model = activeModel) {
  return model.supportsAdditional ? races : races.slice(0, model.minimumPerformances)
}

export function estimate(races: readonly Performance[], d: number, model = activeModel) {
  const inputs = used(races, model)
  if (inputs.length < model.minimumPerformances || inputs.some(r => !r || !model.supports(r.distance)
    || !Number.isFinite(r.time) || r.time <= 0)) return {error:'Check the required races.'}
  if (!model.supports(d)) return {error:'Unsupported target distance.'}
  const prediction = model.predict(races,d)
  if ('error' in prediction) return prediction
  if (!Number.isFinite(prediction.time) || prediction.time < .01 || prediction.time > 86400)
    return {error:'Prediction outside the display range.'}
  const type = inputs.some(r=>r.distance===d) ? 'Recorded' :
    inputs.every(r=>r.distance<d) || inputs.every(r=>r.distance>d) ? 'Extrapolated' : 'Interpolated'
  return {...prediction, type, distance:d, paces:paces(prediction.time,d)}
}

export function equivalents(races: readonly Performance[], target?: number, model=activeModel) {
  const all = new Set([...common, ...used(races,model).map(r=>r.distance)])
  if (target) all.add(target)
  return [...all].sort((x,y)=>x-y).filter(d=>model.supports(d)).map(distance => ({
    distance, result:estimate(races,distance,model)
  }))
}
