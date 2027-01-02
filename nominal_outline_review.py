"""Bounded nominal outline vs a verified ordinary JLC size criterion.

Consumes only parser-produced modern-source receipts. No caller JSON is
authority; no account, quotation, CAM, physical stack, DRC or board pass.
"""
from decimal import Decimal
import math
from surface_finish import normalize_declared_finish

RULE = "BRD-NOMINAL-SOURCE-SIZE"
VERSION = "native_nominal_rounded_outline_review/v1"
SOURCE = "https://www.jlc.com/portal/server_guide_65083.html"
FIELD = "native_modern_pcb_source_evidence"
# This deliberately recognizes only the frozen, officially checked rules.
# A different custom threshold/version/units must be reviewed before use.
_RULES = (
    ("BRD-SIZE-100", "2026-12-29", "board.max_dimension_mm", ">", Decimal("100"),
     "尺寸：长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）"),
    ("BRD-SIZE-MIN", "2026-12-31", "board.min_dimension_mm", "<", Decimal("10"),
     "长宽均 ≤10cm（长或宽小于 1cm 的板不在免费范围）"),
)
MIL_TO_MM = Decimal("0.0254")
# Screening guard, not manufacturing tolerance. In addition to a full
# source outline stroke width, reserve 1um for coordinate arithmetic.
NUMERIC_GUARD_MM = Decimal("0.001")


def _d(v):
    if type(v) not in (int, float) or abs(v) > 1_000_000:
        return None
    if not math.isfinite(v):
        return None
    return Decimal(str(v))


def _rule_scope(ruleset):
    if not isinstance(ruleset, dict) or ruleset.get("error"):
        return None
    rs = ruleset.get("rules")
    cf = ruleset.get("conflicts")
    if not isinstance(rs, dict) or not isinstance(cf, dict):
        return None
    result = []
    for key, since, field, op, limit, quote in _RULES:
        r = rs.get(key)
        if not isinstance(r, dict) or key in cf:
            return None
        c = r.get("condition")
        if (not isinstance(c, dict) or c.get("field") != field or c.get("operator") != op
                or c.get("unit") != "mm" or _d(c.get("threshold")) != limit
                or r.get("rule_id") != key or r.get("version") != "1"
                or r.get("effective_from") != since or r.get("effective_to") != ""
                or r.get("verified") is not True or r.get("verified_date") != "2026-12-31"
                or r.get("source_url") != SOURCE or r.get("source_quote") != quote
                or r.get("applies_to") != ["pcb", "smt_econ"]
                or r.get("severity") != "red" or r.get("voucher_impact") != "voucher_void"):
            return None
        result.append({"rule_id": key, "version": "1", "effective_from": since,
                       "verified_date": "2026-12-31", "source_url": SOURCE,
                       "operator": op, "threshold_mm": float(limit)})
    return result


def _geometry(source):
    if not isinstance(source, dict):
        return None
    straight = source.get("straight_outline_source")
    if straight is not None:
        import native_instance_revision_evidence as revision
        geometry = revision.verify_outline_receipt(straight)
        if geometry is None:
            return None
        dims, stroke, segment_count = geometry
        margin = stroke + NUMERIC_GUARD_MM
        if min(dims) <= margin:
            return None
        return dims, stroke, margin, segment_count
    if source.get("scope_unknown_reason"):
        return None
    shape = source.get("rounded_outline_source")
    if not isinstance(shape, dict):
        return None
    proof = shape.get("nominal_review_source_scope")
    if (not isinstance(proof, dict) or proof.get("verified") is not True
            or proof.get("version") != "single_native_outline_scan/v1"
            or proof.get("pcb_outline_record_count") != 8
            or proof.get("panel_document_count") != 0
            or shape.get("source_outline_closed") is not True
            or shape.get("source_quarter_arcs_tangent_verified") is not True
            or shape.get("source_unit_basis") != "candidate_epru2_mil_calibration_not_per_input_cam"
            or shape.get("candidate_only") is not True
            or shape.get("feeds_coupon") is not False):
        return None
    segments = shape.get("source_segments")
    if not isinstance(segments, list) or len(segments) != 8:
        return None
    # Recompute the endpoint envelope in Decimal; reject malformed or
    # inconsistent source receipt rather than using its rounded floats.
    import native_modern_pcb_source_evidence as native
    rows = []
    coords = []
    widths = []
    for s in segments:
        if not isinstance(s, dict):
            return None
        p, w, sid = s.get("raw_path"), _d(s.get("source_width_units")), s.get("source_id")
        if (not isinstance(p, list) or len(p) not in (5, 6) or
                w is None or w <= 0 or not native._text(sid)):
            return None
        if (len(p) == 5 and p[2] == "L" and s.get("kind") == "line") or (
                len(p) == 6 and p[2] == "ARC" and p[3] == -90 and s.get("kind") == "arc"):
            pair = [_d(x) for x in (p[0], p[1], p[-2], p[-1])]
        else:
            return None
        if any(x is None for x in pair):
            return None
        coords.extend((tuple(pair[:2]), tuple(pair[2:])))
        widths.append(w)
        rows.append({"type": "POLY", "id": sid, "inner": {
            "layerId": 11, "polyType": "NORMAL", "netName": "", "groupId": "",
            "partitionId": None, "locked": False, "width": s["source_width_units"], "path": p}})
    # Re-verify exact single clockwise rounded rectangle and tangent arcs;
    # an endpoint bbox alone cannot establish a closed outline.
    check = native._outline(rows, {11: (None, {"layerType": "OUTLINE", "use": True})})
    if (check.get("source_outline_closed") is not True or
            check.get("source_centerline_envelope_mm") != shape.get("source_centerline_envelope_mm")):
        return None
    ids = [s["source_id"] for s in segments]
    if len(set(ids)) != 8 or proof.get("outline_source_ids") != sorted(ids):
        return None
    dims = [(max(v)-min(v))*MIL_TO_MM for v in zip(*coords)]
    nominal = shape["source_centerline_envelope_mm"]
    if (not all(_d(nominal.get(k)) is not None for k in ("width","height")) or
            [nominal[k] for k in ("width","height")] != [float(x) for x in dims]):
        return None
    stroke = max(widths) * MIL_TO_MM
    margin = stroke + NUMERIC_GUARD_MM
    if min(dims) <= margin:
        return None
    return dims, stroke, margin, 8


def finding(ir, board, coupon_type, ruleset, material=None):
    """Return independent human/AI finding, when source form/option is present."""
    source = ir.get(FIELD) if isinstance(ir, dict) else None
    if not (isinstance(source, dict) and (
            source.get("rounded_outline_candidate_present") is True or
            source.get("straight_outline_candidate_present") is True)):
        if material is None:
            return None
    # No caller-supplied BoardIR in the user JSON route: ir is None.
    out = {"level": "unknown", "rule_id": RULE, "item": "源板框名义尺寸（局部筛查）",
           "detail": "", "advice": "核对原工程板框、实际CAM及适用规则；不代替实际下单审核",
           "coupon_impact": "unknown", "nominal_outline_review": {
               "version": VERSION, "status": "unknown", "comparison_status": "unknown",
               "declared_order_scope_only": True, "feeds_coupon": False,
               "physical_validation": "per_input_cam_not_checked",
               "actual_account_eligibility": "unknown", "actual_price": "unknown",
               "manufacturing_release": "unknown"}}
    ev = out["nominal_outline_review"]
    geometry = _geometry(source)
    if geometry is None:
        ev["reason"] = "unverified_single_closed_source_outline"
        out["detail"] = "没有可证的单一闭链源板框；不从缺失、开口、多环或歧义几何估算尺寸。"
        return out
    dims, stroke, margin, segment_count = geometry
    w, h = dims
    bounds = [(v-margin, v+margin) for v in dims]
    ev.update({"nominal_centerline_mm": {"width": float(w), "height": float(h)},
               "derived_source_unit": "mil", "unit_basis": "native_epru2_format_calibration_not_per_input_cam",
               "source_segment_count": segment_count, "source_closed_loops": 1,
               "max_source_stroke_mm": float(stroke),
               "numeric_screen_guard_mm": float(NUMERIC_GUARD_MM),
               "comparison_guard_mm": float(margin),
               "interval_mm": {k: [float(a),float(b)] for k,(a,b) in zip(("width","height"),bounds)},
               "interval_basis": "nominal_centerline_plus_minus_full_source_stroke_and_numeric_guard_not_fab_tolerance"})
    if segment_count != 8:
        ev["version"] = "native_nominal_straight_closed_outline_review/v1"
    elif isinstance(source.get("straight_outline_source"), dict):
        ev["version"] = "native_nominal_straight_closed_outline_review/v1"
    base = f"源闭链中心线名义尺寸 {w:f}×{h:f}mm（每轴筛查留量±{margin:f}mm，非制造公差）。"
    def unknown(reason, detail):
        ev["reason"] = reason
        out["detail"] = base + detail
        return out
    # Scope is an explicit hypothetical or intended order declaration, not
    # a material measurement or proof of account eligibility.
    if coupon_type not in ("osp", "enig", "general"):
        return unknown("ordinary_jlc_coupon_scope_not_selected",
                       "未明确选择嘉立创普通OSP/沉金/通用券；不套用10–100mm券规则。")
    ev["requested_coupon"] = coupon_type
    material_ok = type(material) is str and material.strip().upper() in ("FR4", "FR-4")
    if not material_ok:
        return unknown("ordinary_fr4_material_scope_unconfirmed",
                       "未确认本次普通FR-4板材场景（实际板材尚未证明）；尺寸规则适用性待确认。")
    if not isinstance(board, dict):
        return unknown("missing_order_context", "订单场景待确认。")
    finish = normalize_declared_finish(board.get("surface_finish"))
    if finish not in ("osp", "enig") or (coupon_type != "general" and coupon_type != finish):
        return unknown("ordinary_surface_finish_scope_unconfirmed",
                       "表面处理未声明或与所选普通券不同；不推断尺寸规则适用性。")
    layers = board.get("layers")
    allowed = {1,2,3,4,5,6} if finish == "osp" else {2,3,4,6}
    if type(layers) is not int or layers not in allowed:
        return unknown("ordinary_pcb_layer_scope_unconfirmed",
                       "下单层数缺失/不在所选普通券层数范围；尺寸规则适用性待确认。")
    if board.get("is_panel") is not False:
        return unknown("single_piece_order_scope_unconfirmed",
                       "未明确单片出货（非拼板）；不把单源板框当实际下单尺寸。")
    ev["declared_order_scope"] = {"factory": "JLC", "coupon": coupon_type, "material": "FR-4",
                                   "surface_finish": finish, "layers": layers, "is_panel": False,
                                   "actual_material_verified": False, "actual_layer_stack_verified": False}
    rules = _rule_scope(ruleset)
    if rules is None:
        return unknown("verified_active_rule_scope_unconfirmed",
                       "当前规则版本、来源、单位或阈值未与已核官方规则吻合；不套阈值。")
    ev["verified_rule_scope"] = rules
    # Explicit contradictory geometry must remain unknown even if one source
    # happens to be far outside a bound. Do not override the old finding.
    for k,(lo,hi) in zip(("width_mm","height_mm"),bounds):
        v = board.get(k)
        if v is not None:
            d = _d(v)
            if d is None or not lo <= d <= hi:
                return unknown("declared_dimensions_conflict_with_nominal_source",
                               "独立尺寸声明与源名义区间冲突，保留原声明判定并待核对。")
    upper = Decimal("100")
    lower = Decimal("10")
    breaches = []
    for k,(lo,hi) in zip(("width","height"),bounds):
        if lo > upper:
            breaches.append({"axis": k, "rule_id": "BRD-SIZE-100", "relation": "above_max",
                             "minimum_nominal_excess_mm": float(lo-upper)})
        if hi < lower:
            breaches.append({"axis": k, "rule_id": "BRD-SIZE-MIN", "relation": "below_min",
                             "minimum_nominal_shortfall_mm": float(lower-hi)})
    if breaches:
        ev.update({"status": "observed_nominal_limit_violation",
                   "comparison_status": "violated", "violations": breaches})
        descriptions = []
        for b in breaches:
            name = "宽" if b["axis"] == "width" else "高"
            if b["relation"] == "above_max":
                descriptions.append(f"{name}的保守区间下界仍大于100mm")
            else:
                descriptions.append(f"{name}的保守区间上界仍小于10mm")
        out.update(level="yellow", detail=base +
                   "已声明嘉立创普通FR-4单片场景；" + "、".join(descriptions) +
                   "，明确违反局部名义尺寸要求。"
                   "不等于确认实际券不可用、费用或制造放行。")
        return out
    if any(lo <= lower <= hi or lo <= upper <= hi for lo,hi in bounds):
        ev["comparison_status"] = "boundary_unknown"
        return unknown("nominal_interval_intersects_limit", "与10/100mm门槛重叠，名义尺寸关系待确认。")
    ev["comparison_status"] = "inside_nominal_interval"
    return unknown("within_size_screen_not_physical_or_order_pass",
                   "仅名义尺寸区间落在10–100mm范围；实际板框、其他工艺及券资格仍待确认。")
