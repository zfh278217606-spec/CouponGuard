#!/usr/bin/env python3
"""Read-only diagnostic for a public EasyEDA Pro PCB sample (not a live DRC test).

Usage: python3 tests/manual_official_sample_probe.py /path/to/PCB.epcb2
This file is deliberately not auto-collected by pytest: the upstream sample is
large, external and separately pinned in docs/AGENT_DIALOGUE.md. JSON reports
current observed differences; process exit 0 means the probe ran, not EDA pass.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eprj3_parser import parse_project, board_to_check_input


def endpoints(path):
    """Read the endpoint sequence of the observed L/ARC shape, not arc extrema."""
    if len(path) < 2 or not all(isinstance(x, (int, float)) for x in path[:2]):
        return None
    result = [(path[0], path[1])]
    i = 2
    while i < len(path):
        command = path[i]
        if command == 'L' and i + 2 < len(path):
            result.append(tuple(path[i + 1:i + 3])); i += 3
        elif command == 'ARC' and i + 3 < len(path):
            # Observed representation: ARC, included angle, endpoint-x, endpoint-y.
            result.append(tuple(path[i + 2:i + 4])); i += 4
        else:
            return None
    if any(not all(isinstance(v, (int, float)) for v in pair) for pair in result):
        return None
    xs, ys = zip(*result)
    return {'width_mm': round((max(xs)-min(xs))*0.0254, 3),
            'height_mm': round((max(ys)-min(ys))*0.0254, 3)}


def probe(path):
    path = Path(path)
    raw = collections.Counter()
    sections = collections.Counter()
    ids_by_section = collections.defaultdict(set)
    segment = -1
    kind = None
    pcb_records = collections.Counter()
    positions_xy = 0
    outline = []
    invalid = 0
    # Independent line reader. DOCHEAD segments are counted separately to
    # reveal IDs that are local to different embedded library documents.
    with path.open(encoding='utf-8') as fh:
        for line_number, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                header, body = line.strip().split('||', 1)
                header = json.loads(header)
                body = json.loads(body[:-1]) if body.endswith('|') and body[:-1] else None
                body = body or {}
                name = header['type']
            except (ValueError, TypeError, KeyError):
                invalid += 1
                continue
            raw[name] += 1
            if name == 'DOCHEAD':
                segment += 1
                kind = body.get('docType')
                sections[str(kind)] += 1
            if 'id' in header:
                ids_by_section[json.dumps(header['id'], sort_keys=True)].add(segment)
            if kind == 'PCB':
                pcb_records[name] += 1
                if name == 'COMPONENT' and isinstance(body.get('x'), (int,float)) and isinstance(body.get('y'), (int,float)):
                    positions_xy += 1
                if name == 'POLY' and (body.get('layerId') == 11 or body.get('polyType') == 'BOARD_OUTLINE'):
                    p = body.get('path')
                    outline.append({'line': line_number, 'path_length': len(p) if isinstance(p,list) else None,
                                    'arc_count': p.count('ARC') if isinstance(p,list) else None,
                                    'endpoint_bounds_only_mm': endpoints(p) if isinstance(p,list) else None})
    ir = parse_project(path)
    check_input = board_to_check_input(ir)
    report = {
        'kind': 'public_official_sample_static_probe_not_live_eda',
        'input_size_bytes': path.stat().st_size,
        'input_sha256': hashlib.file_digest(path.open('rb'), 'sha256').hexdigest(),
        'raw_invalid_lines': invalid,
        'embedded_document_types': dict(sorted(sections.items())),
        'distinct_ids_reused_across_dochead_segments': sum(len(s) > 1 for s in ids_by_section.values()),
        'raw_pcb_records': {k:pcb_records[k] for k in ('COMPONENT','ATTR','NET','PAD_NET','LINE','VIA','LAYER_PHYS')},
        'raw_pcb_components_with_xy': positions_xy,
        'outline_records': outline,
        'board_ir_stats': ir['stats'],
        'board_ir_outline_mm': {k:ir['board'][k] for k in ('width_mm','height_mm')},
        'board_ir_layer_candidates': ir['board']['layers_candidate'],
        'board_ir_components_with_position': sum(bool(c.get('position')) for c in ir['components']),
        'board_ir_components_with_designator': sum(bool(c.get('designator')) for c in ir['components']),
        'check_input_components': len(check_input.get('components', [])),
        'unknown_fields': [x['field'] for x in ir.get('unknowns', [])],
        'warnings_count': len(ir.get('warnings',[])),
    }
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pcb', type=Path)
    args=parser.parse_args()
    print(json.dumps(probe(args.pcb), ensure_ascii=False, indent=2))
