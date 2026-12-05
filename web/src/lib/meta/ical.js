// UI metadata for the built-in "ical" mod (format: see the end of lib/meta.js)
import { CalendarSync, Timer, Trash2 } from '@lucide/svelte'

export default {
  label: 'Calendar (iCal)',
  cat: 'Calendar',
  nodes: {
    event_countdown: { label: 'Countdown', icon: Timer, cat: 'Time & data', desc: 'Time until the next calendar event, e.g. "in 2h 15m"' },
    waste_pickup: { label: 'Waste collection', icon: Trash2, cat: 'Time & data', desc: 'Next bin pickups from an iCal service, tomorrow highlighted' },
  },
  services: {
    ical: { label: 'iCal calendar', icon: CalendarSync, desc: 'Events from any iCal address (Google, Nextcloud, Outlook, iCloud), no sign-in' },
  },
  fields: {
    calendars: ['Calendars', 'Fetching', 'iCal address → color of its marker, e.g. #ff7a59 (empty = automatic). webcal:// works too'],
    types: ['Bin types', 'Content', 'Word in the event title → bin color, e.g. Bio → #a0612b. Checked before the built-in types (Rest, Bio, Papier, Gelb/Wertstoff, Glas)'],
    highlight_color: ['Tomorrow color', 'Appearance'],
  },
}
