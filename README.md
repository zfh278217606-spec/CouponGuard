# CouponGuard — 免费打样工艺风险检查器

下单前 10 秒查清：你的板子会不会让免费打样券失效、要多付多少钱。

个人开发者用免费券打样时，最贵的坑都在下单页才暴露：选了 0.4mm 球距 BGA，
普通板布不出内圈线，被迫盘中孔/HDI，券失效、SMT 还要升标准型；沉金券不覆盖
沉金工艺费；黑色阻焊免费只限 2 层；经济型 SMT 不支持 ≤0.4mm BGA、
<0.4mm 引脚间距、<0402 元件。CouponGuard 把这些限制做成下单前自动检查，
输出红/黄/绿分级的中文报告和替代建议（如换 QFN 封装）。

## 用法

```bash
python3 couponguard.py examples/bga-trap.json
```

输入为板子参数 JSON（板框尺寸、层数、阻焊色、表面处理、元件封装/间距）；
后续版本接入嘉立创 EDA CLI，直接读取 .eprj3 工程自动提取参数。

## 测试案例

| 案例 | 输入 | 期望结论 |
| --- | --- | --- |
| 正常板 | `examples/normal.json` | 🟢 全绿，免费范围内 |
| 0.4mm BGA 板 | `examples/bga-trap.json` | 🔴 BGA 球距 + 🟡 沉金费自付 |
| 超尺寸黑板 | `examples/oversize-black.json` | 🔴 超 10×10cm + 🟡 4 层黑板付费 |

```bash
python3 -m pytest tests -q
```

## 验收表

- [x] 3 个测试工程输出正确分级报告（正常 / 0.4mm BGA / 超尺寸黑板）
- [x] CLI 一条命令完成检查，报告可复现
- [ ] 接入嘉立创 EDA CLI 读取 .eprj3 工程
- [ ] 演示视频

## v0.2（Gemini 审查后修改）

- 沉金费不再写死金额，改为"券不覆盖、随面积/层数浮动、以当期下单页为准"
- 每条规则带 rule_id 和券影响分级（废券级 / 加钱项 / 待确认）
- `--mode pcb_only`：只打 PCB 不走 SMT 时不误报 BGA 红线
- 脏数据（缺失/字符串/非法尺寸）降级为 ⚪ 待确认，不给假绿灯
- `--json` 输出机器可读报告，可接 CI / Agent 工作流
