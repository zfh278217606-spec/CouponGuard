# EasyEDA Viewer 官方全类型测试工程（easyeda/easyeda-viewer，Apache-2.0，epro2 新格式） 公开样本来源与许可

- 样本文件：`full-objects.epro2`（EasyEDA Pro epro2 工程包，原始字节未修改；上游路径 `samples/full-objects-epro2/full-objects.epro2`）
- 大小：1133264 字节
- SHA-256：`b4436365f23a8cace6bd234b1582004766b69759daeeb746d456698b0cdde1b2`
- 来源：GitHub `easyeda/easyeda-viewer`，提交 `f7d4487768be0a56b4746c58dae6e3b0e3e2089a`
  - https://github.com/easyeda/easyeda-viewer/tree/f7d4487768be0a56b4746c58dae6e3b0e3e2089a
  - 原始文件：https://github.com/easyeda/easyeda-viewer/blob/f7d4487768be0a56b4746c58dae6e3b0e3e2089a/samples/full-objects-epro2/full-objects.epro2
- 作者：EasyEDA (easyeda/easyeda-viewer)
- 许可：Apache-2.0（https://github.com/easyeda/easyeda-viewer/blob/f7d4487768be0a56b4746c58dae6e3b0e3e2089a/LICENSE）；上游 `LICENSE` 原文见同目录 `LICENSE`（仅该样本目录适用，CouponGuard 代码仍 MIT）
- 接入日期：2026-12-31（CouponGuard v1.42.0）
- 脱敏：公开开源工程原件，无账号/订单/私信/私有工程信息；保持原字节以固定 SHA-256 供复核，未改写、未脱敏。
- 已知限制/预登记说明：未预登记应判废券的已知制造/连接缺陷（运行前登记，依据公开仓库说明；官方示例/开源工程未列出制造缺陷，不代表完整验证）。官方 viewer 仓库 samples/ 中的全类型测试工程；无预登记废券缺陷。v1.42 修复 epro2 板框 R 矩形路径（x/y/w/h 曾被当点，3910 mil 宽被算成 4195 mil 导致 106.6mm 假红）；修复后 99.314x95.377mm 在免费范围内，3 绿+10 灰。字段/几何/单位仍待 dot 独立复验，不作生产几何或安全放行证据；提取率仅记录识别口径。 v1.45（dot 18:38）：包内 5 个 PCB 文档未明确选板，且 native 混多板元件；板框转 BRD-SIZE-ERR 灰灯（12 灰+1 绿）。
- 当前提取与结果：记录识别口径提取率 0.903361（645/714，仅提取完整度不是准确率）；CLI exit 3，findings 13 条（灰 12，红 0，黄 0，绿 1）；不声明无缺陷，不作真实下单/报价/功能/热/安全认证。
