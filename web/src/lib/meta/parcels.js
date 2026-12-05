// UI metadata for the built-in "parcels" mod (format: see the end of lib/meta.js)
import { Package } from '@lucide/svelte'

export default {
  cat: 'Travel & deliveries',
  services: {
    parcels: { label: 'DHL parcels', icon: Package, desc: 'Status of your DHL parcels; free API key from developer.dhl.com' },
  },
  fields: {
    api_key: ['API key', 'Sign-in', 'developer.dhl.com → My Apps → app with "Shipment Tracking - Unified" → API Key'],
    parcels: ['Parcels', 'Fetching', 'Tracking number → name, e.g. Shoes (empty = end of the number). Max. 250 requests a day: parcels × fetches'],
  },
}
