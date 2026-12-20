# 稼ぐ仕組みの全体像（ダッシュボード）

公開先：https://claude.ai/artifact/CTJmyvXeBvFPJoDYcriGcM

- `index.html`：画面（Data ダッシュボードの files/index.html と同じもの）
- `boxes.json`：15の箱のデータ（datasets/boxes の中身）
- `build.py` + `spec.py`：boxes.json を作る。spec.py は各箱の仕組み（流れ図と作る順番）
- `refresh.py`：`../orca/status/` の状態ファイルで boxes.json を更新する
- `harness.js`：手元で画面を描いて確かめる（Playwright）

更新の手順：Mac mini で `orca/` に状態ファイルを写して push → `python3 build.py && python3 refresh.py` → ダッシュボードに出し直す。
