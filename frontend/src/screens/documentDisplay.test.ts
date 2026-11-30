import { describe, it, expect } from 'vitest'
import { formatDepartment, normalizeDepartment } from './documentDisplay'

// what the forms send is exactly what the backend stores (docs/decisions/
// 0034): only ASCII whitespace is trimmed and only A-Z lowercased; anything
// the backend refuses is left for it to refuse
describe('normalizeDepartment', () => {
  it.each([
    ['finance', 'finance'],
    ['  Finance ', 'finance'],
    ['\tFINANCE\n', 'finance'],
    ['Customer_Support', 'customer_support'],
    ['IT', 'it'],
  ])('sends %j as %j', (typed, sent) => {
    expect(normalizeDepartment(typed)).toBe(sent)
  })

  // the backend gives the same result: Ñ and Ú keep their case, N, A and D
  // are lowercased
  it('lowercases only A to Z, as the backend does', () => {
    expect(normalizeDepartment('Recursos ÑANDÚ')).toBe('recursos ÑandÚ')
  })

  it('leaves a space the backend would refuse for the backend to refuse', () => {
    expect(normalizeDepartment(' finance')).toBe(' finance')
    expect(normalizeDepartment('fin\u0001ance')).toBe('fin\u0001ance')
  })
})

// one formatter for every department shown anywhere; the stored id is never
// changed, only how it reads (docs/decisions/0016, 0034)
describe('formatDepartment', () => {
  it.each([
    ['it', 'IT'],
    ['hr', 'HR'],
    ['finance', 'Finance'],
    ['operations', 'Operations'],
    ['management', 'Management'],
    ['customer_support', 'Customer Support'],
    ['new_department', 'New Department'],
    ['research-and-development', 'Research And Development'],
    ['it_operations', 'IT Operations'],
    ['hr-shared_services', 'HR Shared Services'],
    ['human resources', 'Human Resources'],
    ['  legal__team  ', 'Legal Team'],
  ])('shows %j as %j', (id, label) => {
    expect(formatDepartment(id)).toBe(label)
  })

  // a department added later needs no change here to read well
  it('labels a department it has never seen', () => {
    expect(formatDepartment('logistics_planning')).toBe('Logistics Planning')
  })

  it('leaves letters that are not ASCII as they are, only capitalising the first', () => {
    expect(formatDepartment('recursos_ñandú')).toBe('Recursos Ñandú')
  })

  it('shows nothing for an empty id', () => {
    expect(formatDepartment('')).toBe('')
  })
})
