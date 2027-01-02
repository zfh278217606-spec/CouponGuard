"""CouponGuard 单文件 HTML 报告（v0.6）。

render_html(findings, bill=None, meta=None, cost_breakdown=None)
-> str：离线单文件，内嵌 CSS、无任何外链（无 http/https、
无 src/href 外部资源），所有动态文本经 html.escape 转义防
注入。含红黄绿灰计数卡、Finding 明细表、「不能白嫖的部分」
节（v0.20，传 cost_breakdown 时）、费用账单表（传 bill 时）、
灰灯待确认清单（缺什么/如何补）、打印样式。
"""
import html, math

_LEVELS = [("red", "🔴 红灯", "#c0392b"), ("yellow", "🟡 黄灯", "#b7950b"),
           ("green", "🟢 绿灯", "#1e8449"), ("unknown", "⚪ 待确认", "#616a6b")]

_CSS = """
body{font-family:system-ui,-apple-system,'PingFang SC','Microsoft YaHei',sans-serif;
margin:2em auto;max-width:880px;padding:0 1em;color:#1c1c1c;line-height:1.6}
h1{font-size:1.4em} h2{font-size:1.1em;margin-top:1.6em}
.verdict{font-size:1.05em;font-weight:600}
.cards{display:flex;gap:.6em;flex-wrap:wrap;margin:1em 0}
.card{border:1px solid #ddd;border-radius:8px;padding:.6em 1em;min-width:6em;
text-align:center}
.card .n{font-size:1.6em;font-weight:700}
table{border-collapse:collapse;width:100%;margin:.6em 0}
th,td{border:1px solid #ddd;padding:.45em .6em;text-align:left;vertical-align:top}
th{background:#f4f4f4}
code{background:#f4f4f4;padding:.1em .3em;border-radius:4px}
.meta{color:#666;font-size:.9em}
.pitch-summary{background:#f6f7f8;border:1px solid #ddd;padding:.75em;border-radius:8px}
.pitch-group summary{cursor:pointer;font-weight:600;overflow-wrap:anywhere}
.pitch-group .meta,.finding-source{font-weight:normal;overflow-wrap:anywhere}
.pitch-group table{font-size:.95em}
.finding-source{font-size:.84em;color:#555}
.group-ref{overflow-wrap:anywhere}
@media print{details.pitch-detail:not([open])>*:not(summary){display:block}}
@media print{body{margin:0;max-width:none}.card{break-inside:avoid}
table{break-inside:auto}tr{break-inside:avoid}}
"""


def _esc(val) -> str:
    text = "" if val is None else str(val)
    # v0.18：孤代理编码替换防 write 崩溃；控制/双向字符替换防伪造
    text = text.encode("utf-8", "replace").decode("utf-8")
    text = "".join(
        " " if ch in "\t\r\n" else
        "�" if (ord(ch) < 0x20 or 0x7F <= ord(ch) < 0xA0
                or 0x202A <= ord(ch) <= 0x202E
                or 0x2066 <= ord(ch) <= 0x2069
                or ord(ch) == 0xFEFF) else ch
        for ch in text)
    if len(text) > 10000:
        text = text[:10000] + "…（已截断）"
    return html.escape(text, quote=True)


def _price_text(price) -> str:
    if not isinstance(price, dict):
        return "待确认"
    kind = price.get("kind")
    cur = price.get("currency") or "CNY"
    sym = "¥" if cur == "CNY" else ""
    suffix = "" if cur == "CNY" else f" {cur}"
    try:
        if kind == "money":
            amount = float(price["amount"])
            if math.isfinite(amount) and amount >= 0:
                return f"{sym}{amount:.2f}{suffix}"
        if kind == "range":
            low, high = float(price["low"]), float(price["high"])
            if math.isfinite(low) and math.isfinite(high) \
                    and 0 <= low <= high:
                return f"{sym}{low:.2f}–{sym}{high:.2f}{suffix}"
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    reason = price.get("reason") or "价格待确认（以下单页为准）"
    return f"待确认（{reason}）"


def _verdict(counts, findings=()):
    if not sum(counts.values()):
        return "⚪ 无检查结果，结论待确认"
    if counts["red"]:
        # DRC/电路红灯不等于废券/付费（v0.42 dot 复跑）
        if any(f.get("level") == "red" and f.get("coupon_impact")
               in ("voucher_void", "surcharge") for f in findings):
            return "🔴 免费券大概率失效 / 必须改版或付费"
        from couponguard import SMT_SERVICE_RULE_IDS
        if any(f.get("level") == "red" and f.get("rule_id") in
               SMT_SERVICE_RULE_IDS for f in findings):
            verdict = "🔴 经济型 SMT 不支持（券面与其他工艺待确认，不等于制板券失效）"
            if any(f.get("level") == "red" and f.get("rule_id") not in
                   SMT_SERVICE_RULE_IDS for f in findings):
                verdict += "；另有红灯，逐项复检"
            return verdict
        return ("🔴 有电路/可制造性红灯，必须改版后复检"
                "（不等于废券或必须付费）")
    if counts["unknown"]:
        return "⚪ 有待确认项，补齐数据后复检"
    if counts["yellow"]:
        if any(f.get("level") == "yellow"
               and f.get("coupon_impact") == "surcharge"
               for f in findings):
            return "🟡 有额外自付项待确认；券资格与实际结算以下单页为准"
        return "🟡 有黄灯，按明细复核；不等于确认加钱或券适用"
    return "🟢 本次已检查范围内未报告红、灰或黄灯；实际券资格、费用、服务、下单、制造与电气须分别核实"


def render_html(findings, bill=None, meta=None,
                cost_breakdown=None, ir=None, checked_board=None,
                line_width_review=None) -> str:
    findings = [f for f in findings if isinstance(f, dict)] \
        if isinstance(findings, list) else []
    meta = meta if isinstance(meta, dict) else {}
    counts = {level: 0 for level, _, _ in _LEVELS}
    for f in findings:
        # 非法 level 计入待确认，不被计数洗白成全绿（v0.9）
        counts[f["level"] if f.get("level") in counts else "unknown"] += 1
    title = meta.get("name") or "未命名板"

    parts = ["<!DOCTYPE html>", '<html lang="zh-CN">', "<head>",
             '<meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">',
             f"<title>CouponGuard 报告 — {_esc(title)}</title>",
             f"<style>{_CSS}</style>", "</head>", "<body>",
             f"<h1>CouponGuard 报告 — {_esc(title)}</h1>"]
    meta_bits = []
    if meta.get("rules_version"):
        meta_bits.append(f"规则版本 {_esc(meta['rules_version'])}")
    if meta.get("generated_at"):
        meta_bits.append(f"生成时间 {_esc(meta['generated_at'])}")
    if meta_bits:
        parts.append(f'<p class="meta">{" · ".join(meta_bits)}</p>')
    if line_width_review is not None:
        from source_nominal_width_review import format_composite_status
        parts.append('<p class="verdict" id="composite-verdict">综合状态：'
                     f'{_esc(format_composite_status(counts["red"] > 0))}</p>')
        parts.append('<p class="verdict" id="base-verdict">基础审查结论（不含独立名义线宽）：'
                     f'{_esc(_verdict(counts, findings))}</p>')
        parts.append('<p class="meta">下方原灯号统计仅为基础审查，不含独立线宽旁证。</p>')
    else:
        parts.append(f'<p class="verdict">结论：{_esc(_verdict(counts, findings))}</p>')

    parts.append('<div class="cards">')
    for level, label, color in _LEVELS:
        parts.append(f'<div class="card"><div class="n" style="color:{color}">'
                     f'{counts[level]}</div><div>{label}</div></div>')
    parts.append("</div>")

    # A rendering-only projection, rebuilt from the actual checked BoardIR.
    # If reconstruction fails, the ordinary individual finding rows remain.
    units = {}
    if ir is not None and checked_board is not None:
        try:
            import pitch_review
            units = pitch_review.review_units(findings, ir, checked_board)
        except Exception:
            units = {}
    covered = {i for g in units.values() for i in g["indices"]}
    pitch_indices = {i for i, f in enumerate(findings)
                     if f.get("rule_id") == "SMT-PITCH-CANDIDATE"
                     and f.get("level") == "unknown"}
    units_count = len(units) + len(pitch_indices - covered)
    parts.append("<h2>检查明细</h2>")
    if pitch_indices:
        parts.append(
            '<p class="pitch-summary" id="pitch-review-summary">'
            f'SMT 间距原始灰灯 <strong>{len(pitch_indices)} 条</strong>；'
            f'同库审查视图 <strong>{units_count} 项</strong>'
            f'（{len(units)} 个具来源的库组，'
            f'{len(pitch_indices - covered)} 条独立列出）。'
            '展开可见每条原发现及实际 PCB 文档/实例 ID。'
            '仅展示折叠，原灰灯、判断标准、几何完整性和券资格均不改变。'
            '</p>')
    headings = ("<thead><tr><th>等级</th><th>规则</th><th>项目</th>"
                "<th>详情</th><th>建议</th></tr></thead>")
    parts.append('<table id="finding-table">' + headings + "<tbody>")
    icon = {level: label.split()[0] for level, label, _ in _LEVELS}

    def finding_row(i, members=None):
        f = findings[i]
        source_text = ""
        if members:
            chunks = []
            for m in members:
                chunks.append(
                    f'PCB {m["board_number"]} / {_esc(m["pcb_document"])}'
                    f' · 位号 {_esc(m["designator"])}'
                    f' · 实例 ID {_esc(m["component_id"])}'
                    f' · 明示封装 {_esc(m["explicit_footprint_ref"])}')
            source_text = ('<div class="finding-source">'
                           + "<br>".join(chunks) + "</div>")
        return (
            f'<tr class="finding-row" id="finding-{i}" data-finding-index="{i}">'
            f"<td>{icon.get(f.get('level'), '⚪')}</td>"
            f"<td><code>{_esc(f.get('rule_id'))}</code>"
            f'<br><span class="meta">#{i+1}</span></td>'
            f"<td>{_esc(f.get('item'))}{source_text}</td>"
            f"<td>{_esc(f.get('detail'))}</td>"
            f"<td>{_esc(f.get('advice'))}"
            f'<br><span class="meta">券影响：{_esc(f.get("coupon_impact"))}</span></td>'
            "</tr>")

    for i in range(len(findings)):
        if i in units:
            g = units[i]
            count = len(g["indices"])
            physical_count = sum(len(m) for m in g["members"].values())
            parts.append(
                f'<tr class="pitch-group" id="pitch-group-{i}">'
                '<td colspan="5"><details class="pitch-detail">'
                f'<summary>⚪ 同库审查组 · {count} 条原灰灯 · '
                f'{physical_count} 个 PCB 实例 · '
                f'{_esc(g["library_name"] or g["library_id"])}</summary>'
                f'<p class="meta group-ref">工程：{_esc(g["project"])}'
                f'<br>精确库 ID：{_esc(g["library_id"])}'
                f'<br>库文档：{_esc(g["library_document"])}'
                '<br>以下为同一已识别库的原始发现，不意味着封装几何'
                '完整或 SMT 可放行；不同 PCB 实例仍分别列明。</p>'
                '<table>' + headings + '<tbody>')
            for j in g["indices"]:
                parts.append(finding_row(j, g["members"][j]))
            parts.append("</tbody></table></details></td></tr>")
        elif i not in covered:
            parts.append(finding_row(i))
    parts.append("</tbody></table>")

    if isinstance(cost_breakdown, dict):
        # 不能白嫖的部分（v0.20）：与 CLI 报告/--json/MCP 同口径，
        # 价格未官方核对保持待确认，不编造金额。
        free = cost_breakdown.get("free_possible")
        # v0.70：只认 True/False 本体，1/0 等畸形值不洗绿
        verdict = ("🟢 已检费用项未见废券/加钱（实际券资格与结算以下单页为准）" if free is True else
                   "🔴 不能纯白嫖" if free is False else
                   "⚪ 能否纯白嫖待确认")
        cat_zh = {"voucher_void": "废券级", "surcharge": "加钱项",
                  "unknown": "待确认"}
        parts.append("<h2>不能白嫖的部分</h2>")
        parts.append(f'<p class="verdict">纯白嫖判定：{_esc(verdict)}</p>')
        raw_items = cost_breakdown.get("non_free_items")
        items = [i for i in raw_items if isinstance(i, dict)] \
            if isinstance(raw_items, list) else []
        if items:
            parts.append("<table><thead><tr><th>类别</th><th>规则</th>"
                         "<th>项目/原因</th><th>价格</th><th>修复</th>"
                         "</tr></thead><tbody>")
            for i in items:
                parts.append(
                    "<tr>"
                    f"<td>{_esc(cat_zh.get(i.get('category'), '待确认'))}</td>"
                    f"<td><code>{_esc(i.get('rule_id'))}</code></td>"
                    f"<td>{_esc(i.get('item'))}：{_esc(i.get('reason'))}</td>"
                    f"<td>{_esc(_price_text(i.get('price')))}"
                    f"<br>{_esc(i.get('price_source'))}</td>"
                    f"<td>{_esc(i.get('fix_hint'))}</td>"
                    "</tr>")
            parts.append("</tbody></table>")
        if cost_breakdown.get("summary_for_ai"):
            parts.append(f"<p>给 AI 的一句话："
                         f"{_esc(cost_breakdown['summary_for_ai'])}</p>")

    if isinstance(bill, dict) \
            and isinstance(bill.get("lines"), list) \
            and bill["lines"]:
        parts.append("<h2>费用账单</h2>")
        if bill.get("admission_zh"):
            parts.append(f"<p>SMT 准入：<strong>{_esc(bill['admission_zh'])}"
                         "</strong></p>")
        parts.append("<table><thead><tr><th>项目</th><th>规则</th>"
                     "<th>说明</th><th>金额</th></tr></thead><tbody>")
        for line in bill["lines"]:
            if not isinstance(line, dict):
                continue
            parts.append(
                "<tr>"
                f"<td>{_esc(line.get('item'))}</td>"
                f"<td><code>{_esc(line.get('rule_id'))}</code></td>"
                f"<td>{_esc(line.get('detail'))}</td>"
                f"<td>{_esc(_price_text(line.get('price')))}</td>"
                "</tr>")
        parts.append(
            "<tr><td><strong>合计</strong></td><td></td><td></td>"
            f"<td><strong>{_esc(_price_text(bill.get('total')))}</strong></td></tr>")
        parts.append("</tbody></table>")
        snap = bill.get("snapshot_status")
        snap = snap if isinstance(snap, dict) else {}
        if snap.get("detail"):
            parts.append(f'<p class="meta">⚪ 价格快照：{_esc(snap["detail"])}</p>')

    grays = [i for i, f in enumerate(findings) if f.get("level") == "unknown"]
    parts.append("<h2>基础审查待确认清单（灰灯）</h2>"
                 if line_width_review is not None else "<h2>待确认清单（灰灯）</h2>")
    if grays:
        parts.append("<table><thead><tr><th>规则</th><th>缺什么</th>"
                     "<th>如何补</th></tr></thead><tbody>")
        for i in grays:
            f = findings[i]
            if i in units:
                count = len(units[i]["indices"])
                physical_count = sum(len(m) for m in units[i]["members"].values())
                parts.append(
                    '<tr><td><code>SMT-PITCH-CANDIDATE</code></td>'
                    f'<td>{_esc(units[i]["library_name"] or units[i]["library_id"])}'
                    f'：{count} 条原灰灯、{physical_count} 个 PCB 实例（同库展示）</td>'
                    f'<td><a href="#pitch-group-{i}">查看并展开每条原始发现</a>'
                    '</td></tr>')
                continue
            if i in covered:
                continue
            parts.append(
                "<tr>"
                f"<td><code>{_esc(f.get('rule_id'))}</code></td>"
                f"<td>{_esc(f.get('item'))}：{_esc(f.get('detail'))}</td>"
                f"<td>{_esc(f.get('advice') or '补齐数据后复检')}</td>"
                "</tr>")
        parts.append("</tbody></table>")
    else:
        parts.append("<p>基础审查无待确认项；独立线宽范围仍待确认。</p>"
                     if line_width_review is not None else "<p>无待确认项。</p>")

    parts.append('<p class="meta">CouponGuard 离线报告 · '
                 '提取不到的数据报待确认，绝不给假绿灯 · '
                 '价格以嘉立创官网当期下单页为准</p>')
    parts.append("</body></html>")
    return "\n".join(parts)
