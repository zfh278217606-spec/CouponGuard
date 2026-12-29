# Dot 独立回归：v0.32 券种、外壳和烧录接口，2026-12-29 20:00 (UTC+8)

被测主分支 c6af9fa0925f2e8592fc066c3a60baea48811e9d，Linux 3.12 独立 git archive；pytest 291 passed / 1 AnyIO deprecation warning。仅合成逻辑测试，不代表真实券资格、价格、实物或厂商当期政策。复现：从被测版本根目录 `mkdir -p /tmp/cg-coupon-probe; PYTHONPATH="$PWD" python tests/evidence/manual_coupon_mech_probe.py /tmp/cg-coupon-probe`（脚本来自独立反馈分支）；输出完整输入和 JSON 结果。

## P0 捷配券选择未隔离嘉立创规则

合成输入 400×100mm、2层、5片、样板金额226，选 --coupon jiepei240，实际 CLI 同时输出：
- COUPON-JIEPEI240 green：按代码记录样板金额低于240。
- BRD-SIZE-100 red：400×100 超过嘉立创 100×100 免费券上限、券失效。
- cost_breakdown.free_possible=false，non_free_items=BRD-SIZE-100 voucher_void，exit 1。
80×50 同参数对照 exit 0。目录本身明确记录捷配无板框上限约束（仍待核对）；此矛盾是实际程序跨平台规则污染，而非证明真实捷配可免费。应按券提供方和券面条件选择相应规则集；通用电路/制造风险可保留但不应冒充另一平台废券规则。3D打印/CNC/元器件/SMT等订单类别也需区分，建议独立对照测试。

## P0 已知条件不足、非法金额片数被认定纯免费

80×50 2层对照 exit0/free_possible=true。
- 移除 quantity、board_category、expiry_date，其他不变，exit0/free_possible=true。
- 样板 order_amount_cny=-5，quantity=-2，exit0/free_possible=true。
- 目录 verified=false、领取/使用同月、每月次数等未验证。当前 green 文本明确提示尚需核券，但 cost_breakdown.free_possible=true 对自动代理容易误导。推荐分开方向匹配与已验证可用，缺券关键数据/非法值应灰或输入错误；数量正整数、金额非负且合理，禁止未验证直接确认纯免费。
- is_keyboard=true（按目录明示禁用）且 expiry_date="not a date"，CLI 把已知禁用 red 覆盖为 unknown，exit3；应保留已知不适用，另报日期未知。
- 注入 today=2026-12-29, expiry_date=2026-12-31，临期 yellow 同时 coupon_impact=surcharge；日期只影响使用时间，不代表自付金额。临期单独状态，不冒充加钱项。

## P0 MECH 新增三项也存在缺字段假绿
完整合成对照 3 项 green、exit0。第二组仅删除内壳深度和高度、追加一个接口 pitch=1.27, accessible="INVALID"；MECH-001 只拿宽度算间隙，MECH-002 只拿开孔偏差，MECH-003 把第2个接口未核可达性忽略，三项全部 green、exit0。应分别判定每必需尺寸、每个连接器/接口以及适用范围；已知红灯与未知并列。阈值为测试虚构数字，非工程规格。

## P1 MCP 与 CLI 功能不同步
直接调用 MCP _call_check_board 本地入口（不访问外部服务）分别传 checks=[panel], [silkscreen], [advanced], [mech]，四个请求全部 isError=true，允许列表仅 erc,power,dfm,trace；CLI 本版均已支持。面向 AI 的入口需要同步检查项枚举和实际执行器、并增加协议测试。

此前 v0.26 的 SILK/ADV、层数、PNL-002 缺陷相关文件本轮无变更，未重复旧报告或实板绘制。仅写入独立反馈证据、未改产品代码。
