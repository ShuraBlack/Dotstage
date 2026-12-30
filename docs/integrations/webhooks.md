# Notifications and webhooks

For anyone who wants scripts, phones or a smart home to put things on the display. At the end you can
send notifications and set values from anywhere on your network with one HTTP request.

Both endpoints accept the **notify token** instead of a login. Find it under **System → Network → Notifications**
and treat it like a password ([Security](../../SECURITY.md)). The examples use `dotstage.local`; use your
Pi's name or address.

## Notifications

Notifications appear as an overlay (10 s by default) and in the list
(`notification_list`, dashboard template). Ways to send one:

- The form under **System → Network → Notifications**
- A **webhook** with the `notify_token` from the settings:

```sh
curl -X POST http://dotstage.local/api/notify \
  -H "Authorization: Bearer <notify_token>" -H "Content-Type: application/json" \
  -d '{"title": "Front door", "text": "Someone rang the bell", "color": "#ff4444", "duration": 10}'
```

Several at once take turns: while others wait, each stays for 10 s at most. One that would have to
wait longer than a minute (or came in while the display was off) only goes into the list.

`duration` 0 = list only, no overlay. The token can also be passed as `?token=…`.

- From **Home Assistant**: a `rest_command`, see
  [Home Assistant](home-assistant.md#send-notifications-and-values-from-automations).
- From a **mod**: `api.notify("Title", "Text")`.
- From your **phone**, also outside your network: the `ntfy` service, see
  [Phone notifications](data-sources.md#phone-notifications-ntfy-built-in-mod).

Data: `notify.count`, `notify.last_title`, `notify.last_text`, `notify.last_color`,
`notify.last_time`, `notify._list`. While notifications take turns,
`last_…` is the one on screen. **Custom overlay:** System → Screens → Notification → **Edit**
(a scene with the id `notification`, starting from the built-in look); it is then shown instead of
the built-in overlay. See [Screens](../using/playlist.md#screens-boot-notification-update-wi-fi-idle).

## Variables

Small values you set from outside, e.g. from Home Assistant, a script or a button: they appear as
placeholders `{var.<name>}`. Same token as for notifications:

```sh
curl -X POST "http://dotstage.local/api/vars?token=<notify_token>" -H "Content-Type: application/json"   -d '{"mood": "focus", "timer_end": "+25m"}'
```

- Values are text, numbers or true/false; `null` deletes a variable. Names: letters, digits, `-`, `_`.
- `"+90s"`, `"+25m"`, `"+2h"`, `"+1d"` are turned into the Unix time that far from now, which is what
  timers and countdowns need (`{var.timer_end}`).
- Variables live in memory: after a restart they are gone. `GET /api/vars` lists them (login).

## Timer from anywhere

Timer from anywhere (phone shortcut, Home Assistant …): the `clocks/timer` template counts down to
`{var.timer_end}`, which the [variables webhook](#variables) sets to "now + 25 minutes":

    curl -X POST "http://dotstage.local/api/vars?token=<notify_token>" \
         -H 'Content-Type: application/json' -d '{"timer_end": "+25m"}'

`+90s`, `+2h` and `+1d` work too; `null` clears the timer.
