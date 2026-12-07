// UI metadata for the built-in "github" mod (format: see the end of lib/meta.js)
import { GitBranch } from '@lucide/svelte'

export default {
  cat: 'Smart home & system',
  services: {
    github: { label: 'GitHub', icon: GitBranch, desc: 'CI status, open pull requests and issues, stars of a repository' },
  },
  fields: {
    repo: ['Repository', 'Fetching', 'owner/name, e.g. ShuraBlack/Dotstage'],
    token: ['Access token', 'Sign-in'],
  },
}
