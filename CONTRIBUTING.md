# Contributing

## What belongs in renpy-handheld

Changes that help more than one Ren'Py game on handhelds: loading, memory, rendering, conversion,
and the launcher parts ports share. Behaviour one game needs belongs in that game's port.

The game and the engine stay unmodified. A part replaces as little of the engine as it can, leaves
every case it does not handle to the engine, and can be left out.

## Pull requests

- Keep each pull request to one change a reviewer can read line by line.
- Add or update a test for each behaviour you change, and run the engine tests for every Ren'Py
  release in `versions/`.
- For a performance change, include measurements before and after, with the device and firmware.
- Do not add files from commercial games, including in tests and screenshots.
