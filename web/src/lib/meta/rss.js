// UI metadata for the built-in "rss" mod (format: see the end of lib/meta.js)
import { Rss } from '@lucide/svelte'

export default {
  cat: 'Media & news',
  services: {
    rss: { label: 'News feed (RSS)', icon: Rss, desc: 'Headlines from RSS and Atom feeds for a news ticker, no API key' },
  },
  fields: {
    feeds: ['Feeds', 'Fetching', 'One RSS/Atom address per line, e.g. https://www.tagesschau.de/xml/rss2/'],
    max_items: ['Max. headlines', 'Fetching'],
  },
}
