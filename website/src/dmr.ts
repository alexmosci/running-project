import { activeModel, estimate, type Performance } from './model.ts'

export const legs = [1200, 400, 800, 1600] as const

function permutations(indices: number[]): number[][] {
  if (!indices.length) return [[]]
  return indices.flatMap(i =>
    permutations(indices.filter(j=>j!==i)).map(rest=>[i,...rest]))
}

export const assignments = permutations([0,1,2,3])

export function optimize(team: readonly Performance[][], model=activeModel) {
  if (team.length!==4) return {error:'Enter four runners.'}
  const matrix: number[][] = []
  const warnings = new Set<string>()
  for (const [i,races] of team.entries()) {
    const row: number[] = []
    for (const distance of legs) {
      const result = estimate(races,distance,model)
      if ('error' in result) return {error:'Runner '+(i+1)+' · '+result.error}
      result.warnings.forEach(message=>warnings.add(message))
      row.push(result.time)
    }
    matrix.push(row)
  }

  // Lexicographic enumeration keeps the first assignment on an exact tie.
  let total = Infinity
  let order = assignments[0]
  for (const candidate of assignments) {
    const sum = candidate.reduce((s,runner,leg)=>s+matrix[runner][leg],0)
    if (sum<total) { total=sum; order=candidate }
  }
  if (total>86400) return {error:'Relay total exceeds the 24-hour display range.'}
  const lineup = order.map((runner,i)=>({runner,distance:legs[i],time:matrix[runner][i]}))
  return {total,lineup,warnings:[...warnings]}
}
