# Origin

The files in this folder are the model Bandit v2, which separates film audio into speech, music and sound effects.

- Model and paper: Karn N. Watcharasupat, Chih-Wei Wu, Iroro Orife, "Remastering Divide and Remaster: A Cinematic Audio Source Separation Dataset with Multilingual Support" (arXiv 2407.07275). Source: https://github.com/kwatcharasupat/bandit-v2 (Apache-2.0, see `APACHE-LICENSE`).
- This version was taken from https://github.com/ZFTurbo/Music-Source-Separation-Training, folder `models/bandit_v2` (MIT, Copyright (c) 2024 Roman Solovyev, see `LICENSE`), on 2026-12-21.
- Weights: https://zenodo.org/records/12701995 (`checkpoint-multi.ckpt`, CC BY-SA 4.0). They are not part of this repository. If you publish stems made with these weights, name the source.

Changed for SUPRfox (two places, marked in the code):

- `bandit.py`: base class `nn.Module` instead of `pytorch_lightning.LightningModule`.
- `utils.py`: `hz_to_midi` and `midi_to_hz` as functions of their own instead of an import from `librosa`.
