import { describe, expect, it } from 'vitest'

import { formatDepartment, normalizeDepartment } from './documentDisplay'

describe('formatDepartment', () => {
  it('capitalises a stored department for display', () => {
    expect(formatDepartment('finance')).toBe('Finance')
  })

  it('capitalises every word', () => {
    expect(formatDepartment('human resources')).toBe('Human Resources')
  })

  it('tidies whatever case and spacing it is given', () => {
    expect(formatDepartment('  HUMAN   RESOURCES ')).toBe('Human Resources')
  })

  it('shows nothing when there is no department', () => {
    expect(formatDepartment(undefined)).toBe('')
    expect(formatDepartment('')).toBe('')
  })

  it('changes only how the department reads, never the stored id', () => {
    expect(normalizeDepartment(formatDepartment('finance'))).toBe('finance')
  })
})

describe('formatDepartment with acronyms', () => {
  it('leaves an acronym department in capitals', () => {
    expect(formatDepartment('it')).toBe('IT')
    expect(formatDepartment('hr')).toBe('HR')
  })

  it('does not capitalise an ordinary word that merely looks short', () => {
    expect(formatDepartment('ops')).toBe('Ops')
  })

  it('handles an acronym beside an ordinary word', () => {
    expect(formatDepartment('it support')).toBe('IT Support')
  })
})
