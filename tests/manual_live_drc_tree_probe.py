#!/usr/bin/env python3
"""Reproduce the normalization gap on a genuine JLCEDA 4.1.140 DRC result.

Run: python3 tests/manual_live_drc_tree_probe.py [--require-flat]
Default is an evidence probe: exit 0 if the recorded raw tree is structurally
consistent, even when normalization is incomplete. --require-flat makes loss
of leaf findings an explicit regression failure. This is not an EDA invocation.
"""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from drc_bridge import normalize_official_findings


def leaves(tree):
    for node in tree:
        if isinstance(node.get('list'), list):
            yield from leaves(node['list'])
        elif 'errorType' in node and 'globalIndex' in node:
            yield node


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--require-flat',action='store_true');args=ap.parse_args()
    directory=Path(__file__).resolve().parent/'evidence'
    original=json.loads((directory/'live-pcb-drc-20261229.json').read_text(encoding='utf8'))
    tree=json.loads((directory/'live-pcb-drc-detail-tree-20261229.json').read_text(encoding='utf8'))
    assert original['ok'] and original['value']['baseline']['passed'] is True
    assert original['value']['baseline']['details']==[] and original['value']['after']['passed'] is False
    assert tree==original['value']['after']['details']
    leaf_list=list(leaves(tree));assert len(tree)==2 and len(leaf_list)==4
    assert sum(g['count'] for g in tree)==4
    normalized=normalize_official_findings(tree)
    result={'raw_categories':len(tree),'raw_leaf_count':len(leaf_list),
            'raw_leaf_types':[x['errorObjType'] for x in leaf_list],
            'raw_leaf_all_have_positions':all('pos' in x for x in leaf_list),
            'normalized_count':len(normalized),'normalized_findings':normalized,
            'leaf_count_matches':len(normalized)==len(leaf_list)}
    print(json.dumps(result,ensure_ascii=False,indent=2));return int(args.require_flat and not result['leaf_count_matches'])
if __name__=='__main__':raise SystemExit(main())
