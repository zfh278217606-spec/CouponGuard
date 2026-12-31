# CouponGuard 真实样本 Benchmark

真实口径，与合成变异指标分开计分、分开呈现，禁止合并（见 docs/REAL_BENCHMARK.md）。严格口径：预登记缺陷只报灰灯不算检出。

| 样本 ID | 样本名 | 来源类别 | 脱敏状态 | 预登记缺陷数 | 预期最严重灯色 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| third-party-rp2350-test-4df05174 | RP2350-test 公开测试板（Dave Knell，CC BY 4.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-n20-motorhall-16da13a2 | N20-MotorHall 电机霍尔板（RealCorebb，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-kraken-kit-bitpirate-main-38f81bbf | Kraken-Kit BitPirate 主控板（Lab217MX，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-ant-board-rev1-23bd5b40 | Ant Board Rev1 ATSAMD11 开发板（chilly23，CERN-OHL-S-2.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |

## 真实指标

- 登记合格样本：4 块（已运行计分 4 块，登记不合格拒绝计入 0 块）
- 预登记缺陷检出（Recall）：无样本
- Precision：无样本
- GRAY 占比：1.000（32/32，Wilson95% [0.893, 1.000]）
- 解析成功率：1.000（4/4，Wilson95% [0.510, 1.000]）
- 最严重灯色与预期一致率：1.000（4/4，Wilson95% [0.510, 1.000]）
