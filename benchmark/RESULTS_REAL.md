# CouponGuard 真实样本 Benchmark

真实口径，与合成变异指标分开计分、分开呈现，禁止合并（见 docs/REAL_BENCHMARK.md）。严格口径：预登记缺陷只报灰灯不算检出。

> 当前 v1.99.95 实测说明：20 块公开样本 CLI findings 共 696 条、全部 unknown（696/696）；下表与指标保留 v1.56 历史登记口径（223 条、灰 219/223、绿 4），不把历史登记当当前测量。

| 样本 ID | 样本名 | 来源类别 | 脱敏状态 | 预登记缺陷数 | 预期最严重灯色 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| third-party-rp2350-test-4df05174 | RP2350-test 公开测试板（Dave Knell，CC BY 4.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-n20-motorhall-16da13a2 | N20-MotorHall 电机霍尔板（RealCorebb，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-kraken-kit-bitpirate-main-38f81bbf | Kraken-Kit BitPirate 主控板（Lab217MX，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-ant-board-rev1-23bd5b40 | Ant Board Rev1 ATSAMD11 开发板（chilly23，CERN-OHL-S-2.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-iox-77-devboard-f441a880 | IOX-77 ESP32-C3 + 5×CH32V003 开发板（silkscreen-studio，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-ros-car-stm32-main-fdb5646f | ROS-Car STM32F405 控制板（goatwzz，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-ros-car-rgb-board-fdb5646f | ROS-Car 尾部 RGB 灯板（goatwzz，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-kraken-kit-ethernet-38f81bbf | Kraken-Kit BitPirate Ethernet 模块板（Lab217MX，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-kraken-kit-nfc-38f81bbf | Kraken-Kit BitPirate NFC 模块板（Lab217MX，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-kraken-kit-subghz-38f81bbf | Kraken-Kit BitPirate SubGHz 模块板（Lab217MX，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-ros-car-wireless-serial-fdb5646f | ROS-Car 无线调试串口板（goatwzz，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-micro-profilometer-2c57b3bb | Micro-Profilometer 微轮廓仪主板（Dimsmary，MIT） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-origin-my-user04-dc35d5a8 | 原点 Origin 主板（My-user04，GPL-3.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-stm32-course-board-87f2af34 | STM32 电赛单片机开发板（physicsexpert 课程开源材料，GPL-3.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-esp32-brewha-b57aeef0 | ESP32-S3 Brewpiless 主板（sjpilot/ESP32BrewHA，GPL-3.0） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-easyeda-ra6e2-epro2-f7d44877 | EasyEDA Viewer 官方示例 RA6E2 开发板（easyeda/easyeda-viewer，Apache-2.0，epro2 新格式） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-easyeda-full-objects-epro2-f7d44877 | EasyEDA Viewer 官方全类型测试工程（easyeda/easyeda-viewer，Apache-2.0，epro2 新格式） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-simplefoc-shield-v4-epro2-2a5743bc | SimpleFOCShield v4 电机驱动板（simplefoc/Arduino-SimpleFOCShield，MIT，epro2 新格式） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-easyeda-viewer-fulltest-epro2-f7d44877 | EasyEDA Viewer 官方 viewer_fulltest 测试工程（easyeda/easyeda-viewer，Apache-2.0，epro2） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |
| third-party-easyeda-reuseblock-a3967-epro2-f7d44877 | EasyEDA Viewer 官方 ReuseBlock_A3967 工程（easyeda/easyeda-viewer，Apache-2.0，epro2） | third_party | not_required | 0 | unknown | 检出 0/0，FP 0 |

## 真实指标

- 登记合格样本：20 块（已运行计分 20 块，登记不合格拒绝计入 0 块）
- 预登记缺陷检出（Recall）：无样本
- Precision：无样本
- GRAY 占比：0.982（219/223，Wilson95% [0.955, 0.993]）
- 解析成功率：1.000（20/20，Wilson95% [0.839, 1.000]）
- 最严重灯色与预期一致率：1.000（20/20，Wilson95% [0.839, 1.000]）
