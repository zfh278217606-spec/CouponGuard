"""Pure, conservative HTML review projection. Never changes findings or checks."""
from collections import Counter, defaultdict
import json

RULE = "SMT-PITCH-CANDIDATE"


def _signature(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False)


def review_units(findings, ir, checked_board):
    """Return exact finding-index groups; absent or ambiguous evidence stays single.

    Only one actual BoardIR snapshot is in scope. Membership is proved against
    the checker projection and the complete original candidate_finding object,
    not a matching finding title, board name, pad count, or numeric spacing.
    """
    import eprj3_parser as parser
    import package_pitch

    if not isinstance(ir, dict) or not isinstance(checked_board, dict):
        return {}
    projected = parser.board_to_check_input(ir)
    if projected.get("components") != checked_board.get("components"):
        return {}
    project = ir.get("project") or {}
    name = project.get("name")
    if not isinstance(name, str) or not name.strip():
        return {}
    docs = ir.get("documents") or []
    path_count = Counter(d.get("path") for d in docs)
    pcbs = {d["path"]: i for i, d in enumerate(
        (d for d in docs if d.get("kind") == "pcb"), 1)}
    components = [c for c in ir.get("components") or []
                  if c.get("doc_kind") == "pcb"]
    by_designator = defaultdict(list)
    by_labeled = defaultdict(list)
    by_instance = Counter()
    for c in components:
        by_instance[(c.get("document"), str(c.get("id")))] += 1
        des = c.get("designator")
        if not isinstance(des, str) or not des.strip():
            continue
        by_designator[parser._canonical_id_text(des)].append(c)
        number = pcbs.get(c.get("document"))
        if number is not None:
            by_labeled[f"PCB {number} · {des}"].append(c)
    fps = ir.get("footprints") or []
    index = parser._footprint_index(fps)
    fp_counts = Counter((f.get("id"), f.get("document")) for f in fps)
    current_findings = defaultdict(list)
    for i, f in enumerate(findings):
        if f.get("rule_id") == RULE and f.get("level") == "unknown":
            current_findings[_signature(f)].append(i)
    expected = defaultdict(list)
    for c in projected["components"]:
        candidate = c.get("package_pitch_candidate")
        cname = c.get("name")
        if (not isinstance(candidate, dict) or not isinstance(cname, str)
                or candidate.get("status") != "unknown"
                or candidate.get("feeds_smt") is not False
                or candidate.get("candidate_only") is not True
                or not isinstance(candidate.get("unknown_reasons"), list)
                or not candidate["unknown_reasons"]
                or "ambiguous_pcb_footprint" in candidate["unknown_reasons"]
                or "pin_pitch_mm" in c or "bga_pitch_mm" in c):
            continue
        f = package_pitch.candidate_finding(candidate, None, cname)
        if isinstance(f, dict) and f.get("level") == "unknown":
            expected[_signature(f)].append(c)
    groups = {}
    for fkey, checks in expected.items():
        fs = current_findings.get(fkey, ())
        if len(fs) != 1 or len(checks) != 1:
            continue
        fidx = fs[0]
        c = checks[0]
        cname = c["name"]
        # A board-qualified displayed name can itself be a literal designator;
        # do not choose if two interpretations exist.
        plain = by_designator.get(parser._canonical_id_text(cname))
        labeled = by_labeled.get(cname)
        if plain and labeled:
            continue
        source = plain or labeled
        if not source:
            continue
        keys = {(m.get("document"), str(m.get("id"))) for m in source}
        if (len(keys) != len(source)
                or len({m.get("document") for m in source}) != len(source)
                or any(by_instance[k] != 1 for k in keys)):
            continue
        library = None
        members = []
        for m in source:
            path = m.get("document")
            cid = m.get("id")
            ref = m.get("footprint_ref")
            if (path not in pcbs or path_count[path] != 1
                    or cid is None or isinstance(cid, bool) or not str(cid)
                    or not isinstance(ref, str) or not ref
                    or m.get("footprint_join_status") != "candidate_unverified"):
                break
            fp = parser._unique_footprint(m, index)
            if fp is None:
                break
            fid, fdoc = fp.get("id"), fp.get("document")
            if (ref != fid or not isinstance(fid, str)
                    or not isinstance(fdoc, str) or not fdoc
                    or path_count[fdoc] != 1
                    or fp_counts[(fid, fdoc)] != 1
                    or fp.get("package_pitch_candidate") != c["package_pitch_candidate"]):
                break
            projected_member, actual_fp = parser._component_for_check(m, index)
            if actual_fp is not fp:
                break
            # Only the checker's normal board-qualified/normalized name may
            # differ, never the other projection (declared pitch, package, etc).
            projected_member["name"] = cname
            if projected_member != c:
                break
            if library is not None and fp is not library:
                break
            library = fp
            members.append({"board_number": pcbs[path], "pcb_document": path,
                            "component_id": str(cid),
                            "designator": m["designator"],
                            "explicit_footprint_ref": ref})
        else:
            if library is None or len(members) != len(source):
                continue
            # Scope is the current single project. Same exact library can be
            # a review group across board documents only when each ORIGINAL
            # finding has proved membership; each physical member stays listed.
            # Same library with distinct reported reasons remains separate.
            same_result = {k: v for k, v in findings[fidx].items() if k != "item"}
            group_key = (name, library["id"], library["document"],
                         _signature(same_result))
            group = groups.setdefault(group_key, {
                "project": name, "library_id": library["id"],
                "library_document": library["document"],
                "library_name": library.get("name"),
                "members": {}})
            group["members"][fidx] = members
    units = {}
    for group in groups.values():
        indices = sorted(group["members"])
        group["indices"] = indices
        units[indices[0]] = group
    return units
