#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把独立客户池 leads.json 注入 PWA 模板，产出根目录 index.html 与 PWA 静态资源。"""
import hashlib
import json
import pathlib
import re
import shutil
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL = ROOT / "app" / "index.html"
DATA = ROOT / "data" / "leads.json"
OUT = ROOT / "index.html"
ASSETS = [
    "manifest.webmanifest", "sw.js",
    "icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png",
]


def main():
    leads = json.loads(DATA.read_text(encoding="utf-8"))
    tpl = TPL.read_text(encoding="utf-8")
    bj = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M") + " 北京时间"
    meta = {
        "built_at": bj,
        "origin": "2026-12-31 导入豆包 68 条作起点，此后独立积累",
        "total": len(leads),
    }
    snap = json.dumps(leads, ensure_ascii=False, separators=(",", ":"))
    meta_s = json.dumps(meta, ensure_ascii=False)
    if "</script>" in snap.lower() or "</script>" in meta_s.lower():
        raise SystemExit("数据含 </script> 片段，拒绝构建")
    html, n1 = re.subn(
        r'(<script type="application/json" id="snapshot">).*?(</script>)',
        lambda m: m.group(1) + snap + m.group(2), tpl, count=1, flags=re.S)
    html, n2 = re.subn(
        r'(<script type="application/json" id="meta">).*?(</script>)',
        lambda m: m.group(1) + meta_s + m.group(2), html, count=1, flags=re.S)
    if n1 != 1 or n2 != 1:
        raise SystemExit("模板缺少 snapshot 或 meta 槽，未生成页面")
    OUT.write_text(html, encoding="utf-8")
    missing = []
    for name in ASSETS:
        src = ROOT / "app" / name
        if src.exists():
            shutil.copyfile(src, ROOT / name)
        else:
            missing.append(name)
    sha = hashlib.sha256(html.encode("utf-8")).hexdigest()[:16]
    print(f"BUILD ok leads={len(leads)} bytes={len(html.encode('utf-8'))} sha16={sha} built_at={bj}")
    if missing:
        print("MISSING assets:", ", ".join(missing))


if __name__ == "__main__":
    main()
