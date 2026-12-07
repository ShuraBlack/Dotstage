// Clock faces from the built-in "clocks" mod (src/dotstage/mods_builtin/clocks). German: lib/i18n/de/clocks.js
import { Binary, Clock3, Gamepad, Hourglass, Lightbulb, Timer, WholeWord } from '@lucide/svelte'

export default {
  label: 'Clocks', icon: Clock3, app: 'Pomodoro', page: 'Pomodoro timer remote',
  cat: 'Clocks',
  categories: ['Clocks'],
  nodes: {
    word_clock: { label: 'Word clock', icon: WholeWord, cat: 'Clocks', desc: 'The time in words, e.g. IT IS HALF PAST TWO – letter grid on 64×64' },
    analog_clock: { label: 'Analog clock', icon: Clock3, cat: 'Clocks', desc: 'Dial with hands and a running seconds dot' },
    binary_clock: { label: 'Binary clock', icon: Binary, cat: 'Clocks', desc: 'Hours, minutes and seconds as glowing bits' },
    nixie_clock: { label: 'Nixie clock', icon: Lightbulb, cat: 'Clocks', desc: 'Glowing digits in glass tubes' },
    countdown: { label: 'Countdown & timer', icon: Hourglass, cat: 'Clocks', desc: 'Days, hours, minutes until a date – or a timer set via webhook' },
    pomodoro: { label: 'Pomodoro', icon: Timer, cat: 'Clocks', desc: 'Focus/break timer with a progress ring, controlled from the phone (Mods → clocks → Open)' },
    pong_clock: { label: 'Pong clock', icon: Gamepad, cat: 'Clocks', desc: 'Two paddles play by themselves; the score is the time (hours : minutes)' },
  },
  fields: {
    dim_color: ['Off color', 'Appearance', 'Unlit letters, bits and marks'],
    mark_color: ['Hour marks', 'Appearance'],
    second_color: ['Seconds color', 'Appearance'],
    seconds: ['Show seconds', 'Content'],
    digits: ['Show digits', 'Content', 'The decimal digits under the columns'],
    target: ['Target', 'Content', '2026-12-24 18:00, yearly 12-24, or a placeholder like {var.timer_end}'],
    title: ['Title', 'Content', 'Shown above the countdown'],
    done_text: ['Text when done', 'Content', 'Shown when the time is up; empty = "Done!"'],
    title_color: ['Title color', 'Appearance'],
    focus: ['Focus minutes', 'Content'],
    short_break: ['Break minutes', 'Content'],
    long_break: ['Long break minutes', 'Content'],
    rounds: ['Rounds', 'Content', 'Focus rounds until the long break'],
    focus_color: ['Focus color', 'Appearance'],
    break_color: ['Break color', 'Appearance'],
    long_color: ['Long break color', 'Appearance'],
    score_color: ['Score color', 'Appearance'],
    net_color: ['Net color', 'Appearance'],
  },
}
