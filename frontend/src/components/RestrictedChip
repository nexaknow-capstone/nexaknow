type RestrictedChipProps = {
  /** What the user can't reach — read by screen readers, not shown. */
  detail?: string
}

export function RestrictedChip({ detail }: RestrictedChipProps) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-deny px-2.5 py-0.5 text-xs font-semibold text-deny">
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        className="h-3 w-3"
        aria-hidden="true"
      >
        <rect x="5" y="11" width="14" height="10" rx="2" />
        <path d="M8 11V7a4 4 0 0 1 8 0v4" />
      </svg>
      Restricted
      {detail && <span className="sr-only"> — {detail}</span>}
    </span>
  )
}