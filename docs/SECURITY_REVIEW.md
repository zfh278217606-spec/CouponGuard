# CouponGuard 安全复审（二轮，v0.18）

#嘉立创EDA AI生态热身赛

一轮对抗审查在 v0.9（24 条推演逐项对照代码硬化，
`tests/test_hardening.py`）。本文件是二轮复审结论：范围为
全部 Python 模块（couponguard / eprj3_parser / drc_bridge /
erc / power / dfm / trace / via_in_pad / billing / html_report /
mcp_server / order_params / benchmark / demo）。方法：逐入口
对照真实代码 + 对可疑项写最小复现**实测确认**后再定性；
推演不成立的写明已有防护与依据，不凑数。结论口径与全仓
一致：查不了报灰灯/明确报错，绝不假绿、绝不静默吞错。

## 必修项（实测复现 → 已修 → 回归测试）

| 编号 | 问题（复现方式） | 影响 | 修复 | 测试 |
| --- | --- | --- | --- | --- |
| S2-01 | 终端转义/换行伪造：板名含 `ESC[2K`+`\r`+`\n🟢 [FAKE] 全绿`，报告原文输出可清屏覆写、伪造绿灯行 | 恶意工程/JSON 能让终端报告看起来全绿，与「不假绿」直接冲突 | `couponguard.safe_text()` 统一清洗（控制符/C1/双向控制符→`�`，`\t\r\n`→空格），套用到报告、IR 摘要、CLI 错误输出；`billing.format_bill`、`html_report._esc`、MCP 日志同口径 | `test_safe_text_*`、`test_report_*`、`test_html_and_bill_*` |
| S2-02 | 孤代理崩溃：JSON 板名 `"\ud800bad"`，CLI print 与 `--html` write 抛 UnicodeEncodeError，traceback 退出码 1（冒充红灯）；MCP stdout 同理会断连 | 脏数据崩溃且退出码语义被污染 | `safe_text` 编码替换孤代理；CLI `--json`/`--dump-ir`、MCP `_tool_text`/`emit` 输出前 encode-replace | `test_lone_surrogate_*`（CLI+HTML、MCP serve） |
| S2-03 | FIFO 阻塞：输入 JSON / `--rules` / `--order-config` / `--official-drc-json` / MCP `path` / 工程目录内文档指向 FIFO，`open` 永久阻塞（实测 timeout） | 挂死无输出，CI/MCP 会话被拖死 | 所有文件入口只认普通文件（`stat.S_ISREG`）：CLI 输入与官方 DRC JSON 退出码 2、规则文件整体灰灯报错、order-config 报错、MCP 明确拒绝、解析器文档跳过并警告进灰灯 | `test_fifo_*` |
| S2-04 | TOML 无大小上限：`rules.toml` 与 `--order-config` 整文件 `tomllib.load` 进内存 | 超大配置吃内存（其余输入均有 128MB 上限，唯独 TOML 没有） | 读取上限 16MB（合法文件远小于此），超限明确报错不解析 | `test_oversized_toml_rejected` |

四项修复后原 197 个测试无一改动全过，新增 9 个安全回归
测试（`tests/test_security_review2.py`），全套 208 个。

## 复核已有防护（本轮逐项对照代码，结论：成立，未改）

- **`.epro` ZIP**：成员名穿越拒绝（`..`/绝对路径/盘符）、
  成员数 1000 / 单成员 64MB / 总解压 128MB 上限、读取用
  `read(上限+1)` 防 header 谎报大小、加密成员跳过、只解析
  `.epru` 与 `project2.json`、绝不落盘（无 extract 代码）。
- **工程目录符号链接**：文档 resolve 后必须在工程根内，
  指向外部跳过并警告；用户显式点名的单文件除外（本轮补：
  目录内非普通文件同样跳过，见 S2-03）。
- **MCP 路径白名单**：`path` resolve 后须在白名单根内
  （默认 cwd + 仓库目录，`--allow-root` 扩展）；单行请求
  1M 字符上限且超长行丢弃不吃内存；坏 JSON/深嵌套回
  JSON-RPC error 不崩协议；工具异常走 isError。
- **HTML 报告**：动态文本全 `html.escape(quote=True)`，
  无外链、无脚本注入面（本轮补控制符/孤代理清洗，S2-01/02）。
- **官方 DRC 桥**：嵌套树深度上限 20、叶子上限 10000，
  截断附加灰灯；`probe_lceda` 用参数数组调子进程
  （无 shell），超时 5s，找不到/非零退出结构化灰灯。
- **解析上限**：单文档 128MB / 200 万行 / 单行 8MB，
  超限截断并警告进灰灯；JSON 输入与官方 DRC JSON 128MB
  上限；NaN/Infinity 字面量拒绝；深嵌套 RecursionError
  优雅退出码 2。
- **几何配对复杂度**：盘中孔/走线 stub 用空间网格，
  DFM 阻焊桥两两配对有 2000 上限并灰灯；本轮实测
  2000 焊盘×2000 过孔、5000 元件 ERC、10 万点走线
  均为亚秒级（另有 `tests/test_perf.py` 数量级回归）。
- **无危险原语**：全仓无 eval/exec/pickle/shell=True/
  网络请求；正则均为线性形态，无回溯爆炸面（逐条核对
  `re.*` 调用点）。
- **demo 完整性**：`demo/manifest.json` 登记四样本
  sha256，`run_demo.py` 先验 hash 再跑；样本全合成标注。

## 残余风险与不修理由（如实标注）

- `--html <path>` 可写任意路径：这是用户自己命令行点名的
  输出路径，属预期功能；不做白名单（MCP 无写文件工具）。
- `probe_lceda` 依赖 PATH 查找 `lceda-pro`：PATH 被劫持时
  可能执行同名程序。只在用户显式 `--official-drc` 时触发、
  参数固定 `--help`、有超时；与所有 CLI 工具同等风险，
  记录在案不特殊处理。官方 DRC 真实调用通道接通时须复审。
- findings 数量随元件数线性增长（128MB 输入上限内）：
  报告可能很长但不崩溃、不假绿；暂不截断，避免藏红灯。
- `rules.toml` 文案为本地可信配置：清洗已覆盖终端注入，
  但规则阈值本身的正确性靠官网核对流程
  （`docs/RULE_VERIFICATION_HANDBOOK.md`），非安全边界。
- demo manifest 的 hash 是完整性校验、不是签名：
  能改样本的人也能改 manifest，防的是无意改动与演示
  数据悄悄漂移，不防恶意篡改。
- 真实工程字段布局/坐标单位仍待 dot 复跑（见 README
  验收表）：解析不确定处灰灯，属功能边界非安全问题；
  dot 回报后若新增解析面，须再过一轮复审。

## 复审结论

二轮发现 4 项必修（S2-01~S2-04），全部实测复现、已修复
并有回归测试；一轮防护逐项复核成立。当前无已知未修的
假绿灯/崩溃/阻塞/注入面。下一轮触发条件：官方 DRC 调用
通道接通、真实工程解析面扩大、或新增网络/写文件能力时。
