# CouponGuard 演示视频脚本（约 2:50，9 镜）

#嘉立创EDA AI生态热身赛

> 拍摄前置：优先用公开 IOX-77 原工程和独立 `contact_revision.py` 三类匿名案例现场录制；如使用副屏底板须自行授权脱敏。
> 所有命令均为仓库真实命令，录制时现场运行，不剪辑结果；按最新公开版本重跑，不沿用旧版结论。

**视频标题**：下单前 10 秒查清免费券会不会废——CouponGuard
投板前工艺风险检查 #嘉立创EDA AI生态热身赛

**简介**：CouponGuard 是嘉立创 EDA AI 生态热身赛工具生态赛道
作品：离线读 `.eprj3` 工程，查免费打样券资格、经济型 SMT
准入与费用账单，红黄绿灰中文报告，缺数据灰灯不假绿。
仓库：https://github.com/zfh278217606-spec/CouponGuard
#嘉立创EDA AI生态热身赛

## 分镜

### 镜 1（0:00–0:20）场景与问题
- 画面：副屏底板/选型截图，0.4mm BGA 芯片特写
- 旁白：个人开发者用免费券打样，最贵的坑都在下单页才暴露。
  我这块底板差点选了 0.4mm 球距 BGA，遇到了经济型 SMT 不支持和工艺风险。
  是否需盘中孔、普通制板券及其他贴片方式须另核。CouponGuard 把这类
  发现提前到画板阶段。

### 镜 2（0:20–0:40）克隆与复现
- 画面：终端现场执行
- 命令：
  ```bash
  git clone https://github.com/zfh278217606-spec/CouponGuard.git
  cd CouponGuard
  python3 couponguard.py examples/normal.json
  ```
- 旁白：Python 3.11 以上、零第三方依赖。正常板全绿，退出码 0，
  说明合成输入未触发已检规则，实际券面与下单还需核实。

### 镜 3（0:40–1:05）跑检查：踩坑案例
- 命令：
  ```bash
  python3 couponguard.py examples/bga-trap.json --bill --html report.html
  ```
- 画面：🔴 经济型 SMT 不支持、🟡 沉金实收待核、账单「标准型或其他工艺待确认」、
  金额待确认；切 HTML 报告计数卡与明细表
- 旁白：同一条命令区分已知服务限制与券/费用待确认项。
  价格没核对就不编造数字，账单如实写待确认。

### 镜 4（1:05–1:30）读真实工程
- 命令：
  ```bash
  python3 couponguard.py <副屏底板工程目录> --checks erc,power,dfm
  ```
- 画面：BoardIR 摘要、元件清单、ERC/电源/DFM 结果
- 旁白：直接读嘉立创 EDA 的 `.eprj3` 工程。I2C 地址冲突、
  上拉缺失、电源线宽、盘中孔边距一并查；工程里提取不到的
  字段报灰灯待确认，绝不给假绿灯。

### 镜 5（1:30–1:50）定位 Finding
- 画面：放大一条 🔴 Finding（rule_id、实测值、阈值、建议），
  切 EDA 里对应元件/走线
- 旁白：每条结论带 rule_id、实测证据和替代建议，比如换 QFN
  封装、加大焊盘。评委可按 rule_id 在 rules.toml 里核对来源。

### 镜 6（1:50–2:10）改一处，复跑翻转
- 画面：把 BGA 案例参数改成 QFN 后现场复跑
- 命令：
  ```bash
  python3 couponguard.py examples/bga-trap.json   # 改前 🔴
  # 编辑 JSON：package 改 QFN、去掉 bga_pitch_mm 后
  python3 couponguard.py examples/bga-trap.json   # 改后红灯消失
  ```
- 旁白：改一处、复跑、结论现场翻转——结果是真实运行算出来
  的，不是预设的。

### 镜 7（2:10–2:30）异常处理
- 命令：
  ```bash
  python3 couponguard.py examples/normal.json --rules 不存在.toml
  python3 couponguard.py examples/normal.json --checks bogus
  ```
- 画面：规则文件缺失整体灰灯+明确报错退出码 2；非法参数报错
- 旁白：异常不崩溃、不假绿。规则坏了就整体待确认，宁可
  灰灯也不放行。

### 镜 8（2:30–2:45）完成情况与限制
- 画面：README 验收表，逐项勾选与未勾选项
- 旁白：已完成解析器、规则引擎、ERC、电源、账单、HTML、
  MCP 与 DFM 几何原型，全套自动化测试可复现。限制如实说：
  阈值与价格待对官网逐条核对，官方 DRC 聚合与量化标定
  还在路上。复现方法就是镜 2 的三条命令。

### 镜 9（2:45–2:50）话题结尾
- 画面：仓库主页 + 话题字幕
- 旁白：CouponGuard，投板前先查券。#嘉立创EDA AI生态热身赛

## 拍摄清单

- [ ] 真实工程验证完成后再录镜 4（不用合成 fixture 冒充）
- [ ] 全部命令现场运行，终端字号调大，退出码可见
- [ ] 标题与简介完整保留 `#嘉立创EDA AI生态热身赛`
- [ ] 视频在评审期可正常观看（公开链接、时长约 2:50）
