import { describe, it, expect } from 'vitest'
import { periodRange } from './auditPeriod'

// periods follow the viewer's local calendar and are sent as UTC instants;
// expected values are built with the same local calendar, so these tests
// hold in any timezone (docs/decisions/0035)
const local = (y: number, m: number, d: number) => new Date(y, m, d).toISOString()
const NOW = new Date(2026, 10, 30, 15, 30) // 30 November 2026, 15:30 local

describe('periodRange', () => {
  it('leaves the period open for any time', () => {
    expect(periodRange('any', NOW)).toEqual({ range: {} })
  })

  it('covers today from local midnight to the next one', () => {
    expect(periodRange('today', NOW)).toEqual({ range: { from: local(2026, 10, 30), to: local(2026, 11, 1) } })
  })

  it('counts the last 7 and 30 days as whole local days, today included', () => {
    expect(periodRange('last7', NOW)).toEqual({ range: { from: local(2026, 10, 24) } })
    // 1 to 30 November: 30 days
    expect(periodRange('last30', NOW)).toEqual({ range: { from: local(2026, 10, 1) } })
  })

  it('covers this month and this year, across the year boundary', () => {
    expect(periodRange('month', NOW)).toEqual({ range: { from: local(2026, 10, 1), to: local(2026, 11, 1) } })
    const december = new Date(2026, 11, 31, 23, 59)
    expect(periodRange('month', december)).toEqual({ range: { from: local(2026, 11, 1), to: local(2027, 0, 1) } })
    expect(periodRange('year', NOW)).toEqual({ range: { from: local(2026, 0, 1), to: local(2027, 0, 1) } })
  })

  it('includes both the start and the end day of custom dates', () => {
    expect(periodRange('custom', NOW, { from: '2026-01-31', to: '2026-01-31' })).toEqual({
      range: { from: local(2026, 0, 31), to: local(2026, 1, 1) },
    })
    expect(periodRange('custom', NOW, { from: '2026-11-10', to: '' })).toEqual({
      range: { from: local(2026, 10, 10) },
    })
    expect(periodRange('custom', NOW, { from: '', to: '2026-12-31' })).toEqual({
      range: { to: local(2027, 0, 1) },
    })
    expect(periodRange('custom', NOW)).toEqual({ range: {} })
  })

  it.each([
    ['a reversed range', { from: '2026-11-20', to: '2026-11-10' }, 'The start date must be on or before the end date.'],
    ['a date that does not exist', { from: '2026-02-31', to: '' }, 'Enter dates as day, month and year.'],
    ['text that is not a date', { from: 'yesterday', to: '' }, 'Enter dates as day, month and year.'],
  ])('refuses %s', (_case, custom, problem) => {
    expect(periodRange('custom', NOW, custom)).toEqual({ problem })
  })
})
