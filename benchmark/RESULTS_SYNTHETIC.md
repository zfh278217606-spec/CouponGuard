# CouponGuard Benchmark 结果（合成样本）

> 合成样本实测：正样本为 examples/normal.json 合成富集，缺陷按已知规则形态注入（SEED=20270212 确定性）。本结果只验证检查逻辑对已知缺陷形态的自洽性，不宣称真实工程检出率；真实工程未测，待 dot 实机验证后补。

- SEED：20270212（确定性，可复现：`python3 -m benchmark.runner`）
- 检查套件：基础规则 + ERC + 电源 + 走线；DFM 几何未纳入（阈值未官方核对，strict 全灰灯）
- 严格口径：期望规则只报灰灯不算检出（GRAY 不算 TP）

## 正样本基线

| 正样本 | Finding 数 | 🔴 | 🟡 | 🟢 | ⚪ |
| --- | ---: | ---: | ---: | ---: | ---: |
| normal-2layer-black（合成富集） | 32 | 0 | 0 | 32 | 0 |
| variant-4layer-green（合成） | 32 | 0 | 0 | 32 | 0 |

## 指标（合成变异实测）

- 变异样本 36 个：TP=34 FN=2；正样本 FP=0 TN=64（逐 Finding 计数）
- Precision：1.000（34/34） [0.898, 1.000]
- Recall：0.944（34/36） [0.819, 0.985]
- F1：0.971
- 漏检率：0.056（2/36） [0.015, 0.181]
- FPR：0.000（0/64） [0.000, 0.057]
- GRAY 占比：0.002（2/1224） [0.000, 0.006]（2/1224 条 Finding）

区间为 Wilson score 95% CI。样本量小、缺陷为已知形态注入，指标只说明逻辑自洽，不外推真实工程。

## 变异样本明细

| 正样本 | 算子 | 缺陷 | 期望 | 实际灯色 | 检出 |
| --- | --- | --- | --- | --- | --- |
| normal-2layer-black（合成富集） | oversize_board | 板宽放大到 110mm 超免费券上限 | BRD-SIZE-100 / red | red | ✅ |
| normal-2layer-black（合成富集） | black_board_4layer | 黑色阻焊改 4 层（官网核对：单/四/六层仅绿油，券不可用） | PCB-BLK-2L / red | red | ✅ |
| normal-2layer-black（合成富集） | solder_mask_to_black | 4 层板阻焊色改黑（官网核对：四/六层仅绿油，券不可用） | PCB-BLK-2L / red | red | ✅ |
| normal-2layer-black（合成富集） | enig_finish | 表面处理改沉金（券不覆盖沉金工艺费） | PCB-ENIG-FEE / yellow | yellow | ✅ |
| normal-2layer-black（合成富集） | via_in_pad | 需要盘中孔/特殊工艺（废券级） | PCB-VIA-IN-PAD / red | red | ✅ |
| normal-2layer-black（合成富集） | bga_pitch_04 | 注入 0.4mm 球距 BGA（经济型 SMT 不支持） | SMT-BGA-04 / red | red | ✅ |
| normal-2layer-black（合成富集） | pin_pitch_small | 注入引脚间距 0.3mm < 0.4mm | SMT-PIN-04 / red | red | ✅ |
| normal-2layer-black（合成富集） | micro_package | 注入 0201 微型封装（<0402） | SMT-PKG-MICRO / red | red | ✅ |
| normal-2layer-black（合成富集） | remove_i2c_pullup | 删除 I2C 上拉电阻（开漏总线无法拉高） | ERC-I2C-002 / red | red | ✅ |
| normal-2layer-black（合成富集） | i2c_address_conflict | 同总线注入第二颗 0x36 固定地址器件 | ERC-I2C-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | power_short | 电源网与 GND 别名合并（对地短路） | ERC-PWR-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | floating_power_pin | 电源输入引脚悬空未连接 | ERC-PIN-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | power_trace_narrow | 2A 电源线宽改窄到 0.25mm（IPC-2221 不足） | PWR-WIDTH-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | voltage_drop | 电源走线拉长到 200mm 且线宽 0.3mm（压降超 5%） | PWR-DROP-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | decoupling_far | 去耦电容挪到距电源脚 8mm > 5mm | PWR-DECOUPLE-001 / yellow | yellow | ✅ |
| normal-2layer-black（合成富集） | acute_trace | 注入内夹角约 26.6° 锐角走线（酸液陷阱） | DFM-TRC-001 / red | red | ✅ |
| normal-2layer-black（合成富集） | stub_trace | 注入 5mm 悬空 stub（阈值未核对，strict 灰灯只报实测） | DFM-TRC-002 / unknown | unknown | ❌ |
| normal-2layer-black（合成富集） | neck_trace | 注入相邻段线宽 0.5→0.15mm 缩颈（比值 0.3 < 0.5） | DFM-TRC-003 / yellow | yellow | ✅ |
| variant-4layer-green（合成） | oversize_board | 板宽放大到 110mm 超免费券上限 | BRD-SIZE-100 / red | red | ✅ |
| variant-4layer-green（合成） | black_board_4layer | 黑色阻焊改 4 层（官网核对：单/四/六层仅绿油，券不可用） | PCB-BLK-2L / red | red | ✅ |
| variant-4layer-green（合成） | solder_mask_to_black | 4 层板阻焊色改黑（官网核对：四/六层仅绿油，券不可用） | PCB-BLK-2L / red | red | ✅ |
| variant-4layer-green（合成） | enig_finish | 表面处理改沉金（券不覆盖沉金工艺费） | PCB-ENIG-FEE / yellow | yellow | ✅ |
| variant-4layer-green（合成） | via_in_pad | 需要盘中孔/特殊工艺（废券级） | PCB-VIA-IN-PAD / red | red | ✅ |
| variant-4layer-green（合成） | bga_pitch_04 | 注入 0.4mm 球距 BGA（经济型 SMT 不支持） | SMT-BGA-04 / red | red | ✅ |
| variant-4layer-green（合成） | pin_pitch_small | 注入引脚间距 0.3mm < 0.4mm | SMT-PIN-04 / red | red | ✅ |
| variant-4layer-green（合成） | micro_package | 注入 0201 微型封装（<0402） | SMT-PKG-MICRO / red | red | ✅ |
| variant-4layer-green（合成） | remove_i2c_pullup | 删除 I2C 上拉电阻（开漏总线无法拉高） | ERC-I2C-002 / red | red | ✅ |
| variant-4layer-green（合成） | i2c_address_conflict | 同总线注入第二颗 0x36 固定地址器件 | ERC-I2C-001 / red | red | ✅ |
| variant-4layer-green（合成） | power_short | 电源网与 GND 别名合并（对地短路） | ERC-PWR-001 / red | red | ✅ |
| variant-4layer-green（合成） | floating_power_pin | 电源输入引脚悬空未连接 | ERC-PIN-001 / red | red | ✅ |
| variant-4layer-green（合成） | power_trace_narrow | 2A 电源线宽改窄到 0.25mm（IPC-2221 不足） | PWR-WIDTH-001 / red | red | ✅ |
| variant-4layer-green（合成） | voltage_drop | 电源走线拉长到 200mm 且线宽 0.3mm（压降超 5%） | PWR-DROP-001 / red | red | ✅ |
| variant-4layer-green（合成） | decoupling_far | 去耦电容挪到距电源脚 8mm > 5mm | PWR-DECOUPLE-001 / yellow | yellow | ✅ |
| variant-4layer-green（合成） | acute_trace | 注入内夹角约 26.6° 锐角走线（酸液陷阱） | DFM-TRC-001 / red | red | ✅ |
| variant-4layer-green（合成） | stub_trace | 注入 5mm 悬空 stub（阈值未核对，strict 灰灯只报实测） | DFM-TRC-002 / unknown | unknown | ❌ |
| variant-4layer-green（合成） | neck_trace | 注入相邻段线宽 0.5→0.15mm 缩颈（比值 0.3 < 0.5） | DFM-TRC-003 / yellow | yellow | ✅ |

## 局限

- 正样本与缺陷均为合成构造，未经真实 .eprj3 工程验证；真实字段形态（nets/pins/走线几何）待 dot 实机确认后，须用真实正样本重跑本 benchmark。
- stub 算子期望灰灯：长度阈值未经官方核对，strict 模式只报实测值，严格口径计漏检——这是如实暴露的未检出项，不是调参能消除的。
- 未覆盖：DFM 几何（阈值待核对）、官方 DRC 聚合（命令接口待实机确认）、跨分割/清距等未实现检查。

## 真实工程结果（空表模板，未测）

| 工程 | 来源 | 正样本基线 | 变异数 | TP | FN | FP | Recall [Wilson95] | GRAY 占比 | 日期 |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| （待 dot 真实工程验证后填写） | | | | | | | | | |
