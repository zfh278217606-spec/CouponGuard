# CouponGuard 演示视频脚本（约 2:50，9 镜）

#嘉立创EDA AI生态热身赛

> 拍摄前置：优先用公开 IOX-77 原工程和独立 `contact_revision.py` 三类匿名案例现场录制；如使用副屏底板须自行授权脱敏。
> 所有命令均为仓库真实命令，录制时现场运行，不剪辑结果；按最新公开版本重跑，不沿用旧版结论。

**视频标题**：CouponGuard 投板前可追溯工艺风险检查 #嘉立创EDA AI生态热身赛

**简介**：CouponGuard 是嘉立创 EDA AI 生态热身赛的工程审查工具（对外实际赛道以已批准申报为准）：离线读 `.eprj3` 工程，查免费打样券资格、经济型 SMT
准入与费用账单，红黄绿灰中文报告，缺数据灰灯不假绿。
仓库：https://github.com/zfh278217606-spec/CouponGuard
#嘉立创EDA AI生态热身赛

## 分镜

### 镜 1（0:00–0:20）场景与问题
- 画面：标注为合成的0.4mm BGA参数例与公开仓库；不展示私人底板、订单或账号信息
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
  git rev-parse HEAD
  python3 couponguard.py --version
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

### 镜 4（1:05–1:30）读真实开源工程
- 命令：
  ```bash
  python3 couponguard.py benchmark/samples/iox-77-devboard-f441a880/IOX_77_easyEDA_proj_2026-04-07.epro --json --html ../cg-iox-report.html
  ```
- 画面：当前版实际公开IOX-77（silkscreen-studio，MIT）报告，退出3。
- 旁白：当前版54条全部待确认；没有预登记实际缺陷，不能宣称真实检出率。录制前重新核同版实际结果。

### 镜 5（1:30–1:50）定位 Finding
- 画面：展开真实IOX报告的同库灰灯组，展示原规则编号、实例、来源与原诊断。
- 旁白：45条间距灰灯可展开为13组，最大组26；原始JSON仍有54灰，展示聚合不删除风险。不声称几何完整或物理制造合格。

### 镜 6（1:50–2:10）对照版本变化（原创匿名合成例）
- 画面：先按公开README生成三类匿名JSON，再现场运行：
  ```bash
  python3 contact_revision.py ../cg-contact-cases/02_loss_alternate_declared_graph.old.json ../cg-contact-cases/02_loss_alternate_declared_graph.new.json --json
  ```
- 旁白：实际退出1，一处局部旧正铜接触丢失，合成声明图端点对仍1→1。不是原生整板断网或实物确认。

### 镜 7（2:10–2:30）异常处理
- 命令：
  ```bash
  python3 couponguard.py examples/normal.json --rules 不存在.toml
  python3 couponguard.py examples/normal.json --checks bogus
  ```
- 另运行 README 的比较例03（零适用对，退出3），或展示例01（仅适用范围保留，退出0）。
- 画面：输入/规则失效退出2、差分范围缺失退出3；不因缺证据而判通过。

### 镜 8（2:30–2:45）完成情况与限制
- 画面：README 验收表，逐项勾选与未勾选项
- 旁白：已完成解析器、规则引擎、ERC、电源、账单、HTML、
  MCP 与 DFM 几何原型，全套自动化测试可复现。限制如实说：
  阈值与价格待对官网逐条核对，官方 DRC 聚合与量化标定
  还在路上。复现命令见公开README；当前未报告红灰也不是实际券资格、下单、制造或电气导通许可。

### 镜 9（2:45–2:50）话题结尾
- 画面：仓库主页 + 话题字幕
- 旁白：CouponGuard，投板前先查券。#嘉立创EDA AI生态热身赛

## 拍摄清单

- [ ] 真实IOX原件与当前公开版本复跑一致，明确作者及许可；匿名例标注合成，不用合成冒充真实工程
- [ ] 全部命令现场运行，终端字号调大，退出码可见
- [ ] 标题与简介完整保留 `#嘉立创EDA AI生态热身赛`
- [ ] 视频在评审期可正常观看（公开链接、时长约 2:50）
