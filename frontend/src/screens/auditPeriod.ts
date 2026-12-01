/**
 * The audit log's period filter (docs/decisions/0035). Periods follow the
 * viewer's local calendar (a "day" starts at local midnight) and are sent to
 * the backend as UTC instants: `from` included, `to` excluded.
 */
export type Period = 'any' | 'today' | 'last7' | 'last30' | 'month' | 'year' | 'custom'

export const PERIOD_LABELS: Record<Period, string> = {
  any: 'Any time',
  today: 'Today',
  last7: 'Last 7 days',
  last30: 'Last 30 days',
  month: 'This month',
  year: 'This year',
  custom: 'Custom dates',
}

export type PeriodRange = { from?: string; to?: string }
export type PeriodResult = { range: PeriodRange } | { problem: string }

const DATE = /^(\d{4})-(\d{2})-(\d{2})$/

// local midnight of a calendar day; Date normalises day overflow, so the
// day after the 31st is the 1st of the next month
function localDay(year: number, month: number, day: number): Date {
  return new Date(year, month, day)
}

function parseDate(value: string): Date | null {
  const match = DATE.exec(value)
  if (!match) return null
  const [year, month, day] = [Number(match[1]), Number(match[2]) - 1, Number(match[3])]
  const date = localDay(year, month, day)
  // refuse dates such as 2026-02-31 that Date would silently move
  return date.getFullYear() === year && date.getMonth() === month && date.getDate() === day ? date : null
}

/**
 * The range for a period at `now`. Custom dates are whole days: both the
 * start and the end day are included. Either may be left empty.
 */
export function periodRange(
  period: Period,
  now: Date,
  custom: { from: string; to: string } = { from: '', to: '' }
): PeriodResult {
  const [y, m, d] = [now.getFullYear(), now.getMonth(), now.getDate()]
  switch (period) {
    case 'any':
      return { range: {} }
    case 'today':
      return { range: { from: localDay(y, m, d).toISOString(), to: localDay(y, m, d + 1).toISOString() } }
    case 'last7':
      return { range: { from: localDay(y, m, d - 6).toISOString() } }
    case 'last30':
      return { range: { from: localDay(y, m, d - 29).toISOString() } }
    case 'month':
      return { range: { from: localDay(y, m, 1).toISOString(), to: localDay(y, m + 1, 1).toISOString() } }
    case 'year':
      return { range: { from: localDay(y, 0, 1).toISOString(), to: localDay(y + 1, 0, 1).toISOString() } }
    case 'custom': {
      const start = custom.from ? parseDate(custom.from) : null
      const end = custom.to ? parseDate(custom.to) : null
      if ((custom.from && !start) || (custom.to && !end)) return { problem: 'Enter dates as day, month and year.' }
      const afterEnd = end ? localDay(end.getFullYear(), end.getMonth(), end.getDate() + 1) : null
      if (start && afterEnd && start >= afterEnd) {
        return { problem: 'The start date must be on or before the end date.' }
      }
      return {
        range: {
          ...(start ? { from: start.toISOString() } : {}),
          ...(afterEnd ? { to: afterEnd.toISOString() } : {}),
        },
      }
    }
  }
}
