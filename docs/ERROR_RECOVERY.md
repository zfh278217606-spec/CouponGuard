# CouponGuard 错误恢复

#嘉立创EDA AI生态热身赛

工具的设计原则是「出错就如实报灰灯/退出码，绝不假绿」：
查不了的项不会被悄悄当成通过。本页按症状列恢复步骤，
命令均为仓库真实命令。先记住退出码口径：`0` 全绿或仅黄；
`1` 有红灯；`2` 输入/规则错误；`3` 无红但有灰灯。

## 先做冒烟：区分「工具坏了」还是「你的输入有问题」

```bash
python3 couponguard.py examples/normal.json   # 应全绿、退出码 0
python3 demo/run_demo.py                      # 四样本应全部符合预期
python3 -m unittest discover -s tests         # 全套测试应通过
```

冒烟都正常、只有你的工程报错，问题在输入侧，按下面逐项对；
冒烟也失败，先确认 Python 版本（需 3.11+，用到标准库
`tomllib`）和当前目录是不是仓库根目录。

## 退出码 2：输入/规则错误

| 症状 | 原因 | 恢复 |
| --- | --- | --- |
| `输入读取失败：[Errno 2] No such file or directory` | 路径写错或文件不在当前目录 | 用绝对路径或先 `cd` 到工程目录；确认扩展名是 `.json`/`.epro`/`.epru` 等受支持格式 |
| `输入读取失败：Expecting property name...` | JSON 语法坏了（多逗号、单引号、注释） | 对照 `examples/normal.json` 修字段；JSON 不支持注释与尾随逗号 |
| `RULES-LOAD-ERR` 灰灯 + 退出码 2 | `rules.toml` 不存在/损坏/缺字段，未执行工艺检查 | 恢复仓库自带 `rules.toml`，或 `--rules <路径>` 指定完好文件；不要拿空规则文件凑数，结论待确认不是通过 |
| `--coupon 不认识的券种：foo` | 券种 id 写错 | `python3 couponguard.py --coupons` 看目录，id 或中文名（如 `沉金券`）均可 |
| 无输入直接运行 | 没给输入文件也没给 `--coupons` | 补输入路径，或只看券目录时加 `--coupons` |
| `--official-drc-json` 读失败退出码 2 | 官方 DRC 结果文件不存在/不是合法 JSON | 确认文件路径与内容；没有官方结果就去掉该参数，官方 DRC 项会如实灰灯 |

规则文件损坏时报告仍会输出并明确写「未执行工艺检查，
结论待确认」——这份报告不能用来下单，修好规则复检再说。

## 退出码 3：一堆灰灯

灰灯是「查不了」，不是报错。常见来源与补法：

- `ORDER-PARAMS`：阻焊颜色/表面处理/层数/板厚缺失。
  用 `--solder-mask/--surface-finish/--layers/--board-thickness`
  或 `--order-config` 补齐（见 `examples/order-config.toml`）；
  工具不猜默认值，因为猜错就是假绿。
- `COUPON-*` 待确认：所选券缺判定数据，如 OSP 券缺
  `eda_native` 标记。在板子 JSON 里补对应字段后用
  `--coupon` 复检；字段清单见 `docs/FAQ.md` 捷配券节与
  `coupons.py` 目录说明。
- `IR-COMP-UNKNOWN`：元件没有可识别的封装/间距信息，
  经济型 SMT 适配待确认。回 EDA 补封装/间距属性，或在
  JSON 输入里显式给 pitch；工具不从封装名猜间距。
- `IR-PARSE-WARNINGS`：工程文件有坏行/截断/不识别的记录
  布局。先在 EDA 里重新导出一份工程包再跑；仍警告说明
  字段布局与当前解析器假设不一致，结论按灰灯处理，
  不要当全绿下单。
- DFM/panel/silkscreen/advanced/mech 组灰灯：阈值未与
  官网核对，strict 模式只报实测值。需要判定时在 JSON 里
  带对应 `*_thresholds` 且 `verified: true`（核对来源
  自己负责），否则就把实测值拿去对照官网当期工艺能力。
- 官方 DRC 灰灯：`--official-drc` 的命令接口未实机确认前
  如实灰灯；有官方结果 JSON 时改用 `--official-drc-json`。

灰灯清不掉时按 `docs/FINAL_CHECKLIST.md` 逐项认领：
能确认的写明依据，不能确认的不要当免费下单。

## 退出码 1：红灯

红灯是检查结论不是工具错误：免费券大概率失效。看报告
「不能白嫖的部分」废券级清单，每项有参数级修复建议
（改哪个参数、副作用、复检命令）。改版后重跑同一命令，
确认对应 `rule_id` 消失；决定接受付费的，拿清单去
嘉立创/捷配官网计价器核整单价，工具不编造金额。

## MCP 接入报错

- 路径被拒绝：工程不在白名单根目录内。启动时加
  `python3 mcp_server.py --allow-root <工程目录>`（可多次），
  或设环境变量 `COUPONGUARD_MCP_ROOTS`；符号链接按解析后
  路径判定，链接指向白名单外同样拒绝。
- 工具返回 `isError`：参数非法（券种不认识、下单参数枚举
  越界等），按错误信息改参数；协议层错误走 JSON-RPC error，
  与工具错误分开看。
- 结果里 `has_unknown: true`：等同 CLI 退出码 3 的灰灯，
  不要让智能体当通过汇报，纪律见 `docs/AGENT_GUIDE.md`。

## 数据安全边界

- 工程文件本地解析，不联网、不上传；唯一子进程是
  `--official-drc` 探测 `lceda-pro --help`，不传工程数据，
  详见 `PRIVACY.md`。
- `.epro/.epro2` ZIP 只读解析：拒绝路径穿越成员、超限
  成员跳过、绝不落盘；`.eprj2`（SQLite）明确不解析并灰灯。
- 输入只认普通文件：FIFO/设备文件会被拒绝而不是挂死；
  超大文件/超长行有上限，超限报错而不是吃光内存。

## 还解决不了

带上以下信息提 issue（模板在 `.github/ISSUE_TEMPLATE/`）：
运行命令、退出码、完整报告（脱敏：去掉工程名/账号/路径
里的个人信息）、`rule_id` 与你认为正确的对照证据。
误报/漏报类必须附可核验对照，灰灯本身不算误报。
