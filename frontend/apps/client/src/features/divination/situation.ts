import prompts from '../../../../../../backend/app/readings/situation.json'

export type Situation = Partial<Record<keyof typeof prompts, string>>
export const situationOptions = (field: keyof Situation) =>
  ['', ...Object.keys(prompts[field])].map(value => ({ value, label: value || '跳过' }))

export function usedSituation(value?: Situation) {
  const fields: Situation = {}
  for (const field of Object.keys(prompts) as (keyof Situation)[]) {
    const choice = value?.[field]
    if (choice && Object.prototype.hasOwnProperty.call(prompts[field], choice)) fields[field] = choice
  }
  return Object.keys(fields).length ? fields : undefined
}
export function situationAction(value: Situation) {
  return (Object.entries(value) as [keyof Situation, string][]).map(([field, choice]) =>
    (prompts[field] as Record<string, string>)[choice]).filter(Boolean).join('')
}
