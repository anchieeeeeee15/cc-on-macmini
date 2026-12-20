"""11の箱の表と、状態ファイルの読み書き。write_status.py・track.py・collect_public.py が使う。

金額・損益・口座の数字はここに書かない（R、回数、本数だけ）。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

JST = timezone(timedelta(hours=9))
HOME = Path.home()
STATUS_DIR = HOME / "orca-setup" / "status"
HISTORY_DIR = STATUS_DIR / "history"
STATES = ("on_track", "off_track", "not_running")


@dataclass(frozen=True)
class Box:
    no: int
    name: str
    owner: str
    kpi: str
    target: Optional[float]
    max_age_hours: Optional[int]  # これより古い last_run は「動いていない」。None は本人の箱（記録のみ）

    @property
    def path(self) -> Path:
        return STATUS_DIR / f"{self.name}.json"


BOXES = [
    Box(1, "①デイトレ", "analysis-bot", "今月の合計R（デイトレの枠、Orcaの戦略。reports/ から）", 4.0, 30),
    Box(2, "②100倍オプション", "analysis-bot", "今月の合計R（100倍の枠。reports/ から）", 2.0, 30),
    Box(3, "③素材", "recorder-bot", "前夜の議論の記録があるか（1＝ある）", 1.0, 30),
    Box(4, "④需要メモ", "marketing-bot", "今日の需要メモの数（日英と中国語）", 2.0, 30),
    Box(5, "⑤テキスト", "write", "今日の下書きの本数（drafts/show/今日/）。平日2、土日1", 2.0, 30),
    Box(6, "⑥画像・動画", "video", "直近7日に作った動画の本数", 1.0, 24 * 8),
    Box(7, "⑦投稿", "angie", "直近7日に公開した本数（collect/targets.json に足した URL）", 17.0, 30),
    Box(8, "⑧数字回収", "bunseki", "数字が取れた投稿の数 ÷ 取れる見込みの投稿の数", 1.0, 30),
    Box(9, "⑨個人ブランド事業", "angie", "事業の年の売上（DX/AIX相談・ジュエリー。本人の記録）", None, None),
    Box(10, "⑩投資信託積立", "angie", "今年の積立の月数（22万円/月）", 12.0, None),
    Box(11, "⑪目標の追跡", "plan-check", "外れた箱と動いていない箱の数", 0.0, 30),
]


def find_box(key: str) -> Box:
    k = key.strip()
    for b in BOXES:
        if k in (str(b.no), b.name, b.name[1:]) or k == b.name[0]:
            return b
    raise SystemExit(f"箱が見つからない: {key}（1〜11 か ①デイトレ のような名前）")


def now_jst() -> datetime:
    return datetime.now(tz=JST)


def judge(box: Box, value: Optional[float], target: Optional[float]) -> str:
    if value is None:
        return "not_running"
    if target is None:
        return "on_track"
    if box.no == 11:  # 少ないほどよい
        return "on_track" if value <= target else "off_track"
    return "on_track" if value >= target else "off_track"


def read_status(box: Box) -> Optional[dict]:
    try:
        return json.loads(box.path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_status(box: Box, *, ok: bool, value, target=None, state: Optional[str] = None,
                 note: str = "", kpi: Optional[str] = None, when: Optional[datetime] = None) -> dict:
    target = box.target if target is None else target
    if state is None:
        state = judge(box, value, target)
    if state not in STATES:
        raise SystemExit(f"state は {STATES} のどれか: {state}")
    rec = {
        "box": box.name,
        "owner": box.owner,
        "last_run": (when or now_jst()).isoformat(timespec="seconds"),
        "ok": bool(ok),
        "kpi": kpi or box.kpi,
        "value": value,
        "target": target,
        "state": state,
        "note": note,
    }
    STATUS_DIR.mkdir(parents=True, exist_ok=True)
    tmp = box.path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, box.path)
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    with open(HISTORY_DIR / f"{box.name}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


# ---- 自動で数える（--auto）。どれも何度呼んでも同じ結果になる ----

TRADER = HOME / "orca-trader"
WRITING = HOME / "writing"
COLLECT = HOME / "orca-setup" / "collect"
_R_LINE = re.compile(r"^- (\S+) \S+：約定 .*?([+-]\d+\.\d+)R（")


def _plan_frames() -> dict[str, str]:
    frames: dict[str, str] = {}
    for f in sorted((TRADER / "settings").glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for p in data.get("plans", []) if isinstance(data, dict) else []:
            if isinstance(p, dict) and p.get("plan_id"):
                frames[p["plan_id"]] = p.get("frame", "")
    return frames


def _frame_of(plan_id: str, frames: dict[str, str]) -> str:
    if plan_id in frames:
        return frames[plan_id]
    return "100x" if "100x" in plan_id else "day"


def auto_trade(box: Box, today: date) -> tuple[Optional[float], str]:
    """reports/<東部の日付>.md の R を、今月の分だけ枠ごとに足す。自由演技（free-）と実験（-exp）は数えない。"""
    rdir = TRADER / "reports"
    files = sorted(rdir.glob(f"{today:%Y-%m}-*.md")) if rdir.is_dir() else []
    if not files:
        return None, "~/orca-trader/reports/ に今月の報告がない（場後の振り返りで `orca_trader report --write` が要る）"
    want = "day" if box.no == 1 else "100x"
    frames = _plan_frames()
    total, n = 0.0, 0
    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            m = _R_LINE.match(line)
            if not m:
                continue
            pid = m.group(1)
            if pid.startswith("free-") or "-exp" in pid:
                continue
            if _frame_of(pid, frames) == want:
                total += float(m.group(2))
                n += 1
    return round(total, 2), f"{len(files)}日分の報告、決済{n}回（仮想）"


MARKET_CALENDAR = TRADER / "app" / "orca_trader" / "market_calendar.py"  # 読むだけ（import しない、書き換えない）


def us_holidays() -> tuple[dict[date, str], str]:
    """売買プログラムの休場日の表（HOLIDAYS）を、ファイルの文字として読む。読めなければ空。"""
    import ast
    try:
        tree = ast.parse(MARKET_CALENDAR.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return {}, "休場日の表が読めない"
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "HOLIDAYS" for t in node.targets):
            out = {}
            for k, v in zip(node.value.keys, node.value.values):
                if isinstance(k, ast.Call) and len(k.args) == 3:
                    y, m, d = (a.value for a in k.args)
                    out[date(y, m, d)] = v.value
            return out, str(MARKET_CALENDAR)
    return {}, "休場日の表が見つからない"


def no_trading_night(night: date) -> Optional[str]:
    """日本時間のその夜に米国の取引がなければ理由を返す。夜 N の議論は米国東部の N 日の取引の前なので、N 日を見る。"""
    if night.weekday() >= 5:
        return "土曜の夜" if night.weekday() == 5 else "日曜の夜"
    hol, _ = us_holidays()
    if night in hol:
        return f"米国の休場日（{hol[night]}）"
    return None


def auto_material(today: date) -> tuple[Optional[float], str, Optional[str]]:
    """③：前の夜の記録があるか。取引のない夜で記録がなければ、外れにしない（state は on_track、値は null）。"""
    night = today - timedelta(days=1)
    hits = list((WRITING / "drafts" / "show").glob(f"{night:%Y-%m-%d}_*.md"))
    hits += list((HOME / ".orca" / "bots" / "recorder-bot" / "memory").glob(f"night_{night:%Y-%m-%d}.md"))
    if hits:
        return 1.0, f"{night:%m/%d} の夜の記録 {len(hits)} 件", None
    why = no_trading_night(night)
    if why:
        return None, f"{night:%m/%d} は取引のない夜（{why}）。記録がなくても外れにしない", "on_track"
    return 0.0, f"{night:%m/%d} の夜の記録 0 件", None


def auto_demand(today: date) -> tuple[float, str]:
    d = WRITING / "drafts" / "demand"
    got = [s for s in ("ja-en", "zh") if (d / f"{today:%Y-%m-%d}_{s}.md").exists()]
    return float(len(got)), "出た席：" + ("、".join(got) if got else "なし")


def auto_text(today: date) -> tuple[float, float, str]:
    d = WRITING / "drafts" / "show" / f"{today:%Y-%m-%d}"
    n = len([p for p in d.glob("*.md")]) if d.is_dir() else 0
    target = 2.0 if today.weekday() < 5 else 1.0
    return float(n), target, f"drafts/show/{today:%Y-%m-%d}/ の .md"


def auto_media(today: date) -> tuple[float, str]:
    since = datetime.combine(today - timedelta(days=7), datetime.min.time()).timestamp()
    vids, imgs = 0, 0
    for root in (WRITING / "drafts" / "show", WRITING / "video"):
        if not root.is_dir():
            continue
        for p in root.rglob("*"):
            if not p.is_file() or p.stat().st_mtime < since:
                continue
            ext = p.suffix.lower()
            vids += ext in (".mp4", ".mov", ".webm")
            imgs += ext in (".png", ".jpg", ".jpeg", ".webp")
    return float(vids), f"直近7日 動画{vids}本・画像{imgs}枚"


def load_targets() -> dict:
    try:
        return json.loads((COLLECT / "targets.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def auto_posts(today: date) -> tuple[float, str]:
    since = today - timedelta(days=7)
    n = 0
    for site in load_targets().get("sites", {}).values():
        for p in site.get("posts", []):
            try:
                if date.fromisoformat(p.get("added", "")[:10]) > since:
                    n += 1
            except ValueError:
                pass
    return float(n), "直近7日に targets.json に足した投稿"
