// UI metadata for the built-in "transit" mod (format: see the end of lib/meta.js)
import { BusFront, TrainFront, TramFront } from '@lucide/svelte'

export default {
  cat: 'Travel & deliveries',
  nodes: {
    stop_view: { label: 'At the stop', icon: BusFront, cat: 'Time & data', desc: 'Buses and trains drive up to your stop as their minutes run down' },
    departure_board: { label: 'Departure board', icon: TramFront, cat: 'Time & data', desc: 'Next buses and trains with line, destination and minutes' },
  },
  services: {
    transit: { label: 'Public transport', icon: TrainFront, desc: 'Live departures of a stop via Transitous, no API key' },
  },
  fields: {
    station: ['Station ID', 'Location', 'ID from the stop search, see the help above'],
    to: ['Destination', 'Location', 'Optional: ID of a stop; then only connections from the station to there'],
    server: ['Server', 'Fetching', 'transitous, or a transport.rest address such as https://v6.vbb.transport.rest'],
    results: ['Max. departures', 'Fetching'],
    walk: ['Walking time', 'Location', 'Minutes to the stop; departures you cannot reach are hidden'],
    bus: ['Bus', 'Fetching'], tram: ['Tram', 'Fetching'], subway: ['U-Bahn (subway)', 'Fetching'],
    suburban: ['S-Bahn (suburban)', 'Fetching'], regional: ['Regional trains', 'Fetching'],
    national: ['Long-distance', 'Fetching', 'ICE, IC, EC and coaches such as Flixbus'],
    rows: ['Rows', 'Content', '0 = as many as fit'],
    delay_color: ['Delay color', 'Appearance'],
    cancelled_color: ['Cancelled color', 'Appearance', 'Destination and minutes of cancelled trips'],
    strike_color: ['Strike-through color', 'Appearance', 'Line through cancelled trips'],
    badge_color: ['Badge color', 'Appearance', 'Line badge of vehicle types without their own color'],
    line_colors: ['Line colors', 'Appearance', 'Official line colors when the data has them, else by product'],
    number_color: ['Line number color', 'Appearance', 'Empty = automatic: the official color, black or white where that is hard to read'],
  },
}
