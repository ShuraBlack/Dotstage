// UI metadata for the built-in "todo" mod (format: see the end of lib/meta.js)
import { ListTodo } from '@lucide/svelte'

export default {
  cat: 'Calendar',
  services: {
    todo: { label: 'Todoist', icon: ListTodo, desc: 'Open tasks for today and overdue ones, or any Todoist filter' },
  },
  fields: {
    filter: ['Filter', 'Fetching', 'Todoist filter in English, e.g. today | overdue or #Shopping'],
  },
}
