# Miniapps

## Maple Hollow

A 3D farm game built with the Appsudo framework, using only docs.appsudo.com.
The whole miniapp is the `maplehollow/` folder. Open that folder in Appsudo App Runner.

- `tests/`: run `python3 tests/test_rules.py` and `python3 tests/test_game.py`. They use a small stand-in
  for the engine, written from the docs, so they do not replace a run on a phone.
- `tools/bake_pack.py`: combines chosen models from the farm asset pack into `maplehollow/res/models/pack.bin`.

`pack.bin` contains shapes from a purchased asset pack. Check its licence before making this repository public.
