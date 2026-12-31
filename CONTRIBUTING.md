# Contributing

Thanks for helping! Bug reports, ideas, mods and pull requests are all welcome.

## Reporting bugs

Open an issue with:

- Dotstage version (**System** page or `src/dotstage/__init__.py`), Pi model, OS (`cat /etc/os-release`)
- Panel setup: rows/cols, chain, parallel, GPIO mapping
- What happened vs. what you expected, and the log: `journalctl -u dotstage -n 100`

Security problems please don't post publicly, see [SECURITY.md](SECURITY.md).

## Development

You don't need a matrix: the browser preview is the emulator, on Windows too.
Setup and CLI: [docs/extending/development.md](docs/extending/development.md).

Before you open a pull request:

```sh
pytest
ruff check src tests examples scripts
cd web && npm run check && npm test && npm run build && cd ..   # if you touched the UI
python scripts/gen_docs.py       # if you changed elements, services, settings or templates
python scripts/make_media.py     # if you changed the web UI: screenshots and the README animation
```

- Keep pull requests focused: one fix or feature each.
- New behavior gets a test (see `tests/` for rendering, API and mod examples).
- Code, comments and docs are in English. UI texts are English in the code; German
  translations go into `web/src/lib/i18n/de/`, template texts into the template's `i18n` block.
- Anything that touches the render loop should stay cheap: the reference device is a Pi 3.
- Changes that need real hardware (installer, display, OS tuning): please say what you tested on.

## New elements and services

Most ideas fit into a **mod**, which doesn't need a change to Dotstage itself:
[docs/extending/mods.md](docs/extending/mods.md). Share it as a ZIP or its own repo. Mods that are useful to
almost everyone and need no account can become built-in mods (`src/dotstage/mods_builtin/`);
open an issue first so we can talk about it.

## License

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
