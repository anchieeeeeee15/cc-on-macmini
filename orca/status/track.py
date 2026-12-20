#!/usr/bin/env python3
"""目標の追跡：全部の箱の状態を読み、目標と比べ、外れた箱と動いていない箱を
~/orca-setup/status/追跡_YYYY-MM-DD.md に書く。⑪目標の追跡の状態ファイルも書く。

  python3 ~/orca-setup/status/track.py            # 今日（日本時間）
  python3 ~/orca-setup/status/track.py --weekly   # 直近7日の履歴の数も足す（日曜の振り返り用）

標準ライブラリだけ。金額・損益は書かない。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boxes as B  # noqa: E402


def problems(box: B.Box, st: dict | None, now: datetime) -> list[str]:
    if st is None:
        return ["状態ファイルがない"]
    out = []
    if box.max_age_hours is not None:
        try:
            age = now - datetime.fromisoformat(st["last_run"])
            if age > timedelta(hours=box.max_age_hours):
                out.append(f"最終実行が {age.days}日{age.seconds // 3600}時間前")
        except (KeyError, ValueError):
            out.append("last_run が読めない")
    if st.get("ok") is False:
        out.append("前回の実行が失敗（ok=false）")
    if st.get("state") == "off_track":
        out.append("目標から外れている")
    if st.get("state") == "not_running" and box.max_age_hours is not None:
        out.append("動いていない（not_running）")
    return out


def week_counts(box: B.Box, now: datetime) -> str:
    f = B.HISTORY_DIR / f"{box.name}.jsonl"
    if not f.exists():
        return "0回"
    since = now - timedelta(days=7)
    rows = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            if datetime.fromisoformat(r["last_run"]) >= since:
                rows.append(r)
        except (ValueError, KeyError):
            continue
    on = sum(r.get("state") == "on_track" for r in rows)
    bad = sum(r.get("ok") is False for r in rows)
    return f"{len(rows)}回（目標どおり{on}、失敗{bad}）"


def fmt(v) -> str:
    if v is None:
        return "—"
    return f"{v:g}" if isinstance(v, (int, float)) else str(v)


def refresh_phases() -> None:
    """終わりに status/phases.json（段階表とロードマップの要約）を作り直す。失敗しても本体は止めない。"""
    import subprocess
    script = Path.home() / "orca-setup" / "status" / "phases.py"
    r = subprocess.run([sys.executable, "-I", str(script)], capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        print("phases.py が失敗した（phases.json は前のまま）：" + (r.stderr.strip().splitlines() or ["?"])[-1])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weekly", action="store_true")
    a = ap.parse_args(argv)
    now = B.now_jst()
    rows, off, stale, person = [], [], [], []
    for box in B.BOXES:
        if box.no == 11:
            continue
        st = B.read_status(box)
        ps = problems(box, st, now)
        if st and st.get("note") and ps:
            ps = ps + [f"メモ：{st['note']}"]
        if box.max_age_hours is None:
            person.append(box)
        elif any("外れ" in p for p in ps):
            off.append((box, ps))
        elif ps:
            stale.append((box, ps))
        st = st or {}
        rows.append(f"| {box.name} | {box.owner} | {st.get('state', '—')} | {fmt(st.get('value'))} / {fmt(st.get('target'))} "
                    f"| {st.get('last_run', '—')[5:16].replace('T', ' ')} | {'；'.join(p for p in ps if not p.startswith('メモ：')) or '—'} |"
                    + (f" {week_counts(box, now)} |" if a.weekly else ""))

    n_bad = len(off) + len(stale)
    lines = [f"# 目標の追跡 {now:%Y-%m-%d %H:%M}（日本時間）", "",
             "目標：2027年 仕事＋副業・投資で年5,000万円、2028年 副業・投資だけで年5,000万円。箱と算式は ~/orca-setup/全体像/全体像.md。", "",
             f"外れた箱 {len(off)}、動いていない箱 {len(stale)}。", ""]
    lines += ["| 箱 | 持ち主 | 状態 | 値 / 目標 | 最終実行 | 問題 |" + (" 直近7日 |" if a.weekly else ""),
              "|---|---|---|---|---|---|" + ("---|" if a.weekly else "")] + rows + [""]
    lines.append("## 外れた箱")
    lines += [f"- {b.name}（{b.owner}）：{'、'.join(ps)}" for b, ps in off] or ["- なし"]
    lines += ["", "## 動いていない箱"]
    lines += [f"- {b.name}（{b.owner}）：{'、'.join(ps)}" for b, ps in stale] or ["- なし"]
    if a.weekly:  # 公開ページ（note・Bilibili）とスクショ（X・小红书・Reddit・YouTube）の数字を同じ表で
        sys.path.insert(0, str(B.HOME / "orca-setup" / "collect"))
        import collect_public as C
        lines += ["", "## ⑧の数字（直近7日。出どころは public_page か screenshot）", C.summary_md(7)]
    lines += ["", "## 本人の箱（記録だけ。代わりに動くジョブはない）"]
    for b in person:
        st = B.read_status(b) or {}
        lines.append(f"- {b.name}：{fmt(st.get('value'))}（{st.get('note', '')}）")
    out = B.STATUS_DIR / f"追跡_{now:%Y-%m-%d}.md"
    head = "## 直し方（司会 plan-check がその日のうちに決めて、ここに足す）"
    kept = ["- "]
    if out.exists():  # 同じ日に2回目を回しても、書き足した直し方は消さない
        old = out.read_text(encoding="utf-8")
        if head in old:
            kept = old.split(head, 1)[1].strip("\n").splitlines() or kept
    lines += ["", head] + kept
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    B.write_status(B.find_box("11"), ok=True, value=float(n_bad),
                   note=f"外れた {len(off)}・動いていない {len(stale)}。{out.name}")
    print(out)
    refresh_phases()
    return 0


if __name__ == "__main__":
    sys.exit(main())
