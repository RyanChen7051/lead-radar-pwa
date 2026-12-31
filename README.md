# AI 客源雷达 · 协同版 PWA

独立于飞书豆包「服务商客源雷达」的第二套客户池系统：16 类服务商全口径、每日 08:00 与 14:00 自动补客、公网可安装 PWA，便于发给伙伴查看。

- 线上地址：https://ryanchen7051.github.io/lead-radar-pwa/
- 本地资料夹：`~/Desktop/AI-客源雷达-协同版PWA/`
- 数据起点：2026-12-31 从豆包第二版导入 68 条，此后独立积累，不与豆包共用数据或发布通道。

## 目录结构

| 路径 | 用途 |
|---|---|
| `data/leads.json` | 客户库真源，18 字段 |
| `data/runs.log.jsonl` | 补客台账（date / run / added / total / industries / note），run=1 为 08:00 档，run=2 为 14:00 档；幂等守卫依据 |
| `data/README.md` | 采集口径与去重规则 |
| `app/index.html` | PWA 页面模板，含 `snapshot` 与 `meta` 两个 JSON 槽 |
| `app/manifest.webmanifest` / `app/sw.js` / `app/*.png` | PWA 安装清单、离线缓存与图标 |
| `scripts/build.py` | 把客户池注入模板，产出根目录 `index.html` 并复制 PWA 资源 |
| `scripts/make_icons.py` | 重新生成图标 |
| `index.html` 等根目录文件 | 构建产物，供 GitHub Pages 直接服务，勿手改 |

## 日常使用

- 只重建页面：`python3 scripts/build.py`
- 发布到公网：提交并推送 `main` 分支，GitHub Pages 自动更新。
- 自动补客：`.github/workflows/auto-leads.yml` 在 GitHub Actions 云端按北京时间 08:00（UTC 00:00）与 14:00（UTC 06:00）各跑一轮，完全不依赖本机开机；由 `scripts/cloud_leads.py` 做公开检索、官网核验、去重、入库、重建页面并推送。支持在 Actions 页面手动 `Run workflow` 兜底（可指定档位 run=1/2）。
- 核验口径：GitHub Models 免费额度（同 AI-GB-Sales 体系）判定机构归属；服务不可用时降级为严格规则闸门（必须命中完整产业词、机构特征与真实联系方式）。电话/邮箱/地址/来源必须取自实际抓取的公开页面，查不到留空，绝不编造；`data/runs.log.jsonl` 按 date+run 幂等。

## 边界说明

1. 静态 PWA 自身不能在后台定时联网搜客，但补客由 GitHub Actions 云端执行，关机也会跑；GitHub 定时任务在高峰时段可能延迟，可用 `workflow_dispatch` 手动兜底。
2. 客户池发布在公开 GitHub Pages 仓库，含公开来源的电话与邮箱，任何拿到链接的人都可查看；跟进状态与跟进人仅保存在各自浏览器 localStorage，不跨人同步。
3. 采集口径：只收中国大陆机构；电话只收公开对公号，邮箱只收公开商务/客服邮箱，查不到留空，不写个人手机号。
