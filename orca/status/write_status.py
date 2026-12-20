#!/usr/bin/env python3
"""箱の状態ファイル ~/orca-setup/status/<箱>.json を書く（標準ライブラリだけ）。

使い方:
  python3 ~/orca-setup/status/write_status.py <箱> --auto            # 決まった場所から数えて書く（①〜⑦）
  python3 ~/orca-setup/status/write_status.py <箱> --value 3 --note '…'  # 自分で数えた値を書く
  python3 ~/orca-setup/status/write_status.py <箱> --fail --note '何が失敗したか'
  python3 ~/orca-setup/status/write_status.py --list                 # 箱の一覧

<箱> は 1〜11 か名前（例: 4、④需要メモ、需要メモ）。
state は目標と比べて自動で決まる（--state で上書きできる）。値が分からなければ value は null、state は not_running。
金額・損益・口座の数字は書かない（R、回数、本数だけ）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boxes as B  # noqa: E402


def auto(box: B.Box, today) -> dict:
    if box.no in (1, 2):
        v, note = B.auto_trade(box, today)
        return {"value": v, "note": note}
    if box.no == 3:
        v, note, state = B.auto_material(today)
        return {"value": v, "note": note, **({"state": state} if state else {})}
    if box.no == 4:
        v, note = B.auto_demand(today)
        return {"value": v, "note": note}
    if box.no == 5:
        v, t, note = B.auto_text(today)
        return {"value": v, "target": t, "note": note}
    if box.no == 6:
        v, note = B.auto_media(today)
        return {"value": v, "note": note}
    if box.no == 7:
        v, note = B.auto_posts(today)
        out = {"value": v, "note": note}
        if v == 0:
            out["state"] = "not_running"
            out["note"] = note + "。投稿は本人の「はい」待ち"
        return out
    raise SystemExit(f"{box.name} は --auto がない。⑧は collect_public.py、⑪は track.py が書く。⑨⑩は --value で書く")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="箱の状態ファイルを書く")
    ap.add_argument("box", nargs="?")
    ap.add_argument("--auto", action="store_true", help="決まった場所から数える")
    ap.add_argument("--value", type=float)
    ap.add_argument("--target", type=float)
    ap.add_argument("--state", choices=B.STATES)
    ap.add_argument("--note", default="")
    ap.add_argument("--fail", action="store_true", help="今回の実行が失敗した（ok=false）")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)

    if a.list or not a.box:
        for b in B.BOXES:
            print(f"{b.no:>2} {b.name}  持ち主 {b.owner}  KPI {b.kpi}  目標 {b.target}")
        return 0

    box = B.find_box(a.box)
    fields = {"value": a.value, "target": a.target, "state": a.state, "note": a.note}
    if a.auto:
        got = auto(box, B.now_jst().date())
        for k, v in got.items():
            if k == "note":
                fields["note"] = (v + ("。" + a.note if a.note else "")).strip("。")
            elif fields.get(k) is None:
                fields[k] = v
    rec = B.write_status(box, ok=not a.fail, value=fields["value"], target=fields["target"],
                         state=fields["state"], note=fields["note"])
    print(json.dumps(rec, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
