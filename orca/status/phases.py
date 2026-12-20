#!/usr/bin/env python3
"""段階表の3本と紐づけ表と status/*.json から、status/phases.json と各段階表の「紐づく作業」の表を作る。

  python3 ~/orca-setup/status/phases.py           # 書く（中身が同じなら書かない。何度動かしても同じ結果）
  python3 ~/orca-setup/status/phases.py --check   # 書かずに、要約だけ表示する

読むもの：~/orca-setup/全体像/段階表_トレード.md・段階表_発信.md・段階表_事業.md、全体像/紐づけ表.md、
status/<箱>.json、collect/targets.json、~/orca-trader/logs/audit-*.jsonl（決済の回数だけ）、
~/orca-trader/research/daytrade_sim/data/opt/（日付の数だけ）、`orca automations list --json`（有効か無効かだけ。読めなければ表の値）。
金額・損益は読まない・書かない。標準ライブラリだけ。
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boxes as B  # noqa: E402

DOCS = B.HOME / "orca-setup" / "全体像"
OUT = B.STATUS_DIR / "phases.json"
LINES = {"trade": ("トレード", DOCS / "段階表_トレード.md"),
         "content": ("発信", DOCS / "段階表_発信.md"),
         "business": ("事業", DOCS / "段階表_事業.md")}
LINK_TABLE = DOCS / "紐づけ表.md"
JA2KEY = {v[0]: k for k, v in LINES.items()}
CIRCLED = "①②③④⑤⑥⑦⑧⑨"
PROGRESS = ("済", "動いている", "止まっている", "まだ", "見られない")
MARK = "<!-- 紐づく作業 段階{n} ここから"
END = "<!-- 紐づく作業 段階{n} ここまで -->"


def clean(s: str) -> str:
    return re.sub(r"\*\*", "", s).strip()


# ---------- 段階表を読む ----------

def parse_line(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"<!-- 紐づく作業 段階\d+ ここから.*?ここまで -->", "", text, flags=re.S)
    lines = text.split("\n")
    m = re.search(r"今どこか[：:]\s*\**\s*段階(\d+)([^\n]*)", text)
    current = int(m.group(1)) if m else None
    current_text = clean("段階" + m.group(1) + m.group(2)) if m else ""
    phases = []
    heads = [(i, re.match(r"^## 段階(\d+)[：\s]\s*(.+)$", l)) for i, l in enumerate(lines)]
    heads = [(i, h) for i, h in heads if h]
    for idx, (i, h) in enumerate(heads):
        end = next((k for k in range(i + 1, len(lines)) if lines[k].startswith("## ")), len(lines))
        body = lines[i + 1:end]
        ph = {"no": int(h.group(1)), "name": clean(h.group(2)), "period": "", "conditions": [],
              "owner_turns": [], "notes": []}
        if any(l.startswith("| 期間 |") for l in body):
            _parse_table_phase(body, ph)
        else:
            _parse_bullet_phase(body, ph)
        phases.append(ph)
    return {"current_phase": current, "current_text": current_text, "phases": phases}


def _cells(body, key):
    for l in body:
        m = re.match(rf"^\| {key} \| (.*) \|\s*$", l)
        if m:
            return [clean(x) for x in m.group(1).split("<br>") if clean(x)]
    return []


def _parse_table_phase(body, ph):
    ph["period"] = " ".join(_cells(body, "期間"))
    for c in _cells(body, "次へ進む条件"):
        if c and c[0] in CIRCLED:
            ph["conditions"].append({"no": CIRCLED.index(c[0]) + 1, "text": c[1:].strip()})
        elif ph["conditions"] and not c.startswith("※"):
            ph["conditions"][-1]["text"] += " " + c
        else:
            ph["notes"].append(c)
    if not ph["conditions"] and ph["notes"]:  # 丸数字のない1文だけの条件（最後の段階など）
        ph["conditions"].append({"no": 1, "text": " ".join(ph["notes"])})
        ph["notes"] = []
    ph["owner_turns"] = [c.lstrip("・").strip() for c in _cells(body, "本人の番") if c.lstrip("・").strip()]


def _parse_bullet_phase(body, ph):
    mode = None
    for l in body:
        if l.startswith("- "):
            mode = None
            m = re.match(r"^- (期間|次へ進む条件|本人の番|WorkBuddy 接続)[^：]*：\s*(.*)$", l)
            if not m:
                continue
            key, rest = m.group(1), clean(m.group(2))
            if key == "期間":
                ph["period"] = rest
            elif key == "次へ進む条件":
                mode = "cond"
            elif key == "本人の番":
                mode = "turn"
                if rest:
                    ph["owner_turns"].append(rest)
            elif key == "WorkBuddy 接続":
                mode = "turn"
                ph["notes"].append("WorkBuddy 接続：" + rest)
        elif mode == "cond":
            m = re.match(r"^\s+(\d+)\.\s+(.*)$", l)
            if m:
                ph["conditions"].append({"no": int(m.group(1)), "text": clean(m.group(2))})
        elif mode == "turn":
            m = re.match(r"^\s+-\s+(.*)$", l)
            if m:
                t = clean(m.group(1))
                ph["owner_turns"].append(re.sub(r"^本人の番：", "", t))


# ---------- 紐づけ表を読む ----------

def _md_tables(text: str) -> list[list[list[str]]]:
    tables, cur = [], []
    for l in text.split("\n"):
        if l.startswith("|"):
            cur.append([c.strip() for c in l.strip().strip("|").split("|")])
        elif cur:
            tables.append(cur)
            cur = []
    if cur:
        tables.append(cur)
    return [t[2:] for t in tables if len(t) > 2]  # 見出しと区切りを除く


def parse_effect(s: str) -> list[tuple[str, int, list[int]]]:
    out = []
    if s.strip() in ("", "なし"):
        return out
    for part in s.split(";"):
        m = re.match(r"^\s*(トレード|発信|事業)\s+段階(\d+)(?:\s+条件([\d,]+))?\s*$", part)
        if not m:
            raise SystemExit(f"紐づけ表の「効く段階」が読めない: {part!r}")
        conds = [int(x) for x in m.group(3).split(",")] if m.group(3) else []
        out.append((JA2KEY[m.group(1)], int(m.group(2)), conds))
    return out


def read_links():
    works_t, conds_t = _md_tables(LINK_TABLE.read_text(encoding="utf-8"))[:2]
    works = []
    for r in works_t:
        kind, name, place, owner, effect, progress = (r + [""] * 6)[:6]
        works.append({"kind": kind, "name": name, "place": place, "owner": owner,
                      "effect": parse_effect(effect), "progress": progress})
    conds = {}
    for r in conds_t:
        line, ph, c, target, source, done = (r + [""] * 6)[:6]
        conds[(JA2KEY[line], int(ph), int(c))] = {"target": target, "source": source, "done": done == "済"}
    return works, conds


# ---------- 進み具合と今の値 ----------

def automation_states() -> dict[str, str]:
    try:
        r = subprocess.run(["orca", "automations", "list", "--json"], capture_output=True, text=True, timeout=30)
        autos = json.loads(r.stdout)["result"]["automations"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        return {}
    out = {}
    for a in autos:
        if not a.get("rrule"):
            out[a["id"][:8]] = "済" if a.get("lastRunAt") else ("動いている" if a.get("enabled") else "止まっている")
        else:
            out[a["id"][:8]] = "動いている" if a.get("enabled") else "止まっている"
    return out


def overlay_progress(works) -> None:
    autos = automation_states()
    for w in works:
        m = re.match(r"automation ([0-9a-f]{8})", w["place"])
        if m and m.group(1) in autos:
            w["progress"] = autos[m.group(1)]
        elif w["kind"] == "状態ファイル" and w["place"].endswith(".json") and "phases" not in w["place"]:
            st = None
            try:
                st = json.loads(Path(w["place"].replace("~", str(B.HOME), 1)).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                w["progress"] = "止まっている"
            if st:
                w["progress"] = "止まっている" if st.get("state") == "not_running" or st.get("ok") is False else "動いている"
        if w["progress"] not in PROGRESS:
            w["progress"] = "まだ"


def _frames() -> dict[str, str]:
    frames = {}
    for f in sorted((B.TRADER / "settings").glob("*.json")):
        try:
            for p in json.loads(f.read_text(encoding="utf-8")).get("plans", []):
                frames[p["plan_id"]] = p.get("frame", "")
        except (OSError, ValueError, KeyError, AttributeError):
            continue
    return frames


def _exits(frame: str, since: str = "") -> int:
    frames, n = _frames(), 0
    for f in sorted((B.TRADER / "logs").glob("audit-*.jsonl")):
        if f.stem[6:] < since:
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            pid = e.get("plan", "")
            if e.get("event") != "exit_filled" or pid.startswith("free-") or "-exp" in pid:
                continue
            fr = frames.get(pid) or ("100x" if "100x" in pid else "day")
            n += fr == frame
    return n


def source_value(src: str):
    if src == "公開累計":
        return sum(len(s.get("posts", [])) for s in B.load_targets().get("sites", {}).values())
    if src == "オプション日数":
        d = B.TRADER / "research" / "daytrade_sim" / "data" / "opt"
        return len({p.stem[:10] for p in d.glob("????-??-??*")}) if d.is_dir() else 0
    if src == "100倍回数":
        return _exits("100x")
    if src == "本線回数":
        return _exits("day", since="2026-12-21")
    return None


# ---------- まとめる ----------

def build():
    works, cond_info = read_links()
    overlay_progress(works)
    data = {}
    for key, (ja, path) in LINES.items():
        line = parse_line(path)
        for ph in line["phases"]:
            ph["id"] = f"{key}-{ph['no']}"
            ph["current"] = ph["no"] == line["current_phase"]
            for c in ph["conditions"]:
                info = cond_info.get((key, ph["no"], c["no"]), {})
                c["id"] = f"{key}-{ph['no']}-{c['no']}"
                c["target"] = info.get("target") or None
                c["value"] = source_value(info.get("source", ""))
                c["done"] = bool(info.get("done")) or "（済" in c["text"]
            ph["works"] = [{"kind": w["kind"], "name": w["name"], "place": w["place"], "owner": w["owner"],
                            "conditions": e[2], "progress": w["progress"]}
                           for w in works for e in w["effect"] if e[0] == key and e[1] == ph["no"]]
            ph["progress"] = {"conditions_done": sum(c["done"] for c in ph["conditions"]),
                              "conditions_total": len(ph["conditions"])}
        data[key] = {"name": ja, "file": str(path), **line}
    kinds = {}
    for w in works:
        k = kinds.setdefault(w["kind"], {"linked": 0, "unlinked": 0})
        k["linked" if w["effect"] else "unlinked"] += 1
    unlinked = [{"kind": w["kind"], "name": w["name"], "place": w["place"]} for w in works if not w["effect"]]
    return data, kinds, unlinked


def render_block(ph) -> str:
    rows = ["| 作業 | 種類 | 持ち主 | 効く条件 | 進み具合 |", "|---|---|---|---|---|"]
    for w in ph["works"]:
        cs = "・".join(f"条件{c}" for c in w["conditions"]) or "段階の項目"
        rows.append(f"| {w['name']}（{w['place']}） | {w['kind']} | {w['owner']} | {cs} | {w['progress']} |")
    if len(rows) == 2:
        rows.append("| まだない | | | | |")
    return f"**紐づく作業（段階{ph['no']}）**\n\n" + "\n".join(rows)


def write_md(data, dry: bool) -> list[str]:
    changed = []
    for key, (ja, path) in LINES.items():
        text = path.read_text(encoding="utf-8")
        new = text
        for ph in data[key]["phases"]:
            start, end = MARK.format(n=ph["no"]), END.format(n=ph["no"])
            m = re.search(re.escape(start) + r".*?-->\n.*?" + re.escape(end), new, flags=re.S)
            if not m:
                continue
            head = new[m.start():new.index("-->", m.start()) + 3]
            new = new[:m.start()] + head + "\n" + render_block(ph) + "\n" + end + new[m.end():]
        if new != text:
            changed.append(path.name)
            if not dry:
                path.write_text(new, encoding="utf-8")
    return changed


def input_mtime() -> str:
    files = [p for _, p in LINES.values()] + [LINK_TABLE, B.COLLECT / "targets.json"]
    files += list(B.STATUS_DIR.glob("[①②③④⑤⑥⑦⑧⑨⑩⑪]*.json"))
    files += list((B.TRADER / "logs").glob("audit-*.jsonl"))
    ts = max((p.stat().st_mtime for p in files if p.exists()), default=0)
    return datetime.fromtimestamp(ts, tz=B.JST).isoformat(timespec="seconds")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    data, kinds, unlinked = build()
    changed = write_md(data, dry=a.check)
    out = {"updated_at": input_mtime(), **data, "link_counts": kinds, "unlinked": unlinked}
    js = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    if not a.check:
        old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if js != old:
            tmp = OUT.with_suffix(".json.tmp")
            tmp.write_text(js, encoding="utf-8")
            tmp.replace(OUT)
    for key in LINES:
        d = data[key]
        print(f"{d['name']}：段階{len(d['phases'])}つ、今 {d['current_text'][:40]}、"
              f"紐づく作業 {sum(len(p['works']) for p in d['phases'])}件")
    print("紐づけの数：" + "、".join(f"{k} {v['linked']}（紐づかない {v['unlinked']}）" for k, v in kinds.items()))
    if changed:
        print("表を書き直した段階表：" + "、".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
