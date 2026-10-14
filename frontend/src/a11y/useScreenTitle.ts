// src/a11y/useScreenTitle.ts
//
// WCAG 2.2 SC 2.4.2 Page Titled.
//
// axe checks that a <title> exists, not that it describes the current screen,
// so one static title across every screen passes the automated scan and fails
// the criterion. This app has no router, so there is nothing that would update
// the title on its own.

import { useEffect } from 'react'

const APP_NAME = 'NexaKnow'

/**
 * Sets the browser tab title for the current screen.
 *
 * Pass the screen's own name only — the app name is appended here so it stays
 * consistent and never doubles up. Falls back to the app name alone when the
 * screen is unknown.
 */
export function useScreenTitle(title: string | undefined): void {
  useEffect(() => {
    document.title = title ? `${title} · ${APP_NAME}` : APP_NAME
  }, [title])
}
