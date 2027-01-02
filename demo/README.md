# CouponGuard 演示数据包（v0.18）

#嘉立创EDA AI生态热身赛

绿 / 黄 / 红 / 灰四色灯各一个样本，**全部合成构造、非真实
工程导出**，每个样本 JSON 内带 `synthetic: true` 与构造说明。
用途：评审/新用户一条命令复现四种结论与退出码，不依赖
真实工程文件。

## 一键复现

```bash
python3 demo/run_demo.py
```

逐样本先验 `manifest.json` 登记的 sha256，再以子进程跑
`couponguard.py <样本> --json --html …`（与手动运行同口径），
断言退出码、最严重灯色与关键 rule_id；报告写
`demo/output/<样本>.txt` / `.html`，汇总
`demo/output/summary.json`。全部符合预期退出码 0，
任一不符退出码 1，manifest 损坏退出码 2。

## 样本与预期

| 样本 | 构造 | 预期灯色 | 退出码 |
| --- | --- | --- | --- |
| `green-normal.json` | 80×50mm、2 层绿板、OSP、QFN 0.5mm | 🟢 全绿 | 0 |
| `yellow-enig.json` | 同上改沉金 ENIG，实际费用待核（不认定必自付或必0） | 🟡 黄（PCB-ENIG-FEE） | 0 |
| `red-bga.json` | 0.4mm 球距 BGA，经济型 SMT 不支持；券面/工艺另核 | 🔴 红（SMT-BGA-04） | 1 |
| `gray-unknown.json` | 缺下单参数 + 元件无封装信息 | ⚪ 灰（ORDER-PARAMS 等） | 3 |

来源、sha256 与逐样本预期见 `manifest.json`。改动样本文件
必须同步更新 manifest 的 hash 与预期，否则 `run_demo.py`
会报 hash 不符——这是防「演示数据被悄悄换掉」的完整性检查，
不是故障。

退出码语义：`0` 本次 findings 无红/灰（可含黄）；`1` 有红；`2` 输入/规则错误；
`3` 无红有灰，CI 不得把灰灯当通过。绿灯只表示本次已检规则未报告红、灰或黄灯，不表示可下单或制造。
