// UI metadata for the built-in "ical" mod (format: see the end of lib/meta.js)
import { CalendarSync, Timer } from '@lucide/svelte'

export default {
  nodes: {
    event_countdown: { label: 'Countdown', icon: Timer, cat: 'Time & data', desc: 'Time until the next calendar event, e.g. "in 2h 15m"' },
  },
  services: {
    ical: { label: 'iCal calendar', icon: CalendarSync, desc: 'Events from any iCal address (Google, Nextcloud, Outlook, iCloud), no sign-in' },
  },
  fields: {
    calendars: ['Calendars', 'Fetching', 'iCal address → color of its marker, e.g. #ff7a59 (empty = automatic). webcal:// works too'],
  },
}
