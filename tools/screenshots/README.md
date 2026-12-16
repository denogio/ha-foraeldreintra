# Screenshots

`harness.html` renders the ForældreIntra Lovelace cards with a mock `hass` built from
`demo-states.json` (invented demo family Anna, Jonas and Lars Bøgh; "now" is frozen at
Tuesday 2026-12-15 15:30 Europe/Copenhagen). `shoot.py` serves the repo root, opens the
harness in Chromium and writes PNGs to `docs/images/`.

## Regenerate screenshots

```sh
uv run --with playwright python tools/screenshots/shoot.py
```

Chromium must be installed for Playwright (`~/.cache/ms-playwright`); if the bundled
revision is missing, the script falls back to any installed Chromium. Output:
`family-light.png`, `family-dark.png`, `family-mobile-light.png`,
`family-one-child-dark.png`, `homework-light.png`.

Check only (no screenshots; fails on console errors or missing child names):

```sh
uv run --with playwright python tools/screenshots/shoot.py --check
```

## Regenerate the demo states

```sh
FORAELDREINTRA_DUMP_STATES=$PWD/tools/screenshots/demo-states.json \
  ~/.cache/phcc/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_demo_states.py
```

## Look at the harness manually

```sh
python -m http.server 8123   # from the repo root
```

Open `http://localhost:8123/tools/screenshots/harness.html?theme=dark&view=family`.
Query parameters: `theme=light|dark`, `view=family|homework`,
`children=Anna%20Bøgh,Lars%20Bøgh`, `now=2026-12-16T09:00:00%2B01:00`.
