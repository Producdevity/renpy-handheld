# Contributing

## Scope

renpy-handheld contains changes that help more than one Ren'Py game on handhelds: loading, memory use,
rendering, conversion and launcher functions. Changes for a single game belong in the port of that game.

- Do not change the files of the game or of the Ren'Py runtime.
- Replace as little of Ren'Py as possible. Pass cases that a part does not support to Ren'Py.
- Keep every part optional.

## Pull requests

- Make one change per pull request.
- Install [pre-commit](https://pre-commit.com) and run `pre-commit install` once. `pre-commit run --all-files`
  checks the whole repository.
- Add or update a test for each change in behaviour.
- Run the engine tests for every Ren'Py release in `versions/`.
- For performance changes, include measurements before and after, with the device and firmware.
- Do not add files from commercial games, including in tests and screenshots.
