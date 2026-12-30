"""Independent, synthetic changes to a public historical sanitized fixture.
Run with the candidate source path; does not start EDA or touch any real board.
Exit 1 when documented P0 controls still fail; separate coverage/geometry gaps
are printed as evidence, not release pass criteria.
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile

ap = argparse.ArgumentParser()
ap.add_argument('--source', required=True, type=Path, help='isolated candidate checkout')
ap.add_argument('--pad-history', type=Path, default=Path(__file__).with_name('v049-padshape-sanitized.json'))
args = ap.parse_args()
sys.path.insert(0, str(args.source.resolve()))
import eprj3_parser as parser
import cam_semantics as cam
history = json.loads(args.pad_history.read_text(encoding='utf-8'))
smd = next(x['array_redacted'] for x in history['standalone'] if x['name']=='SMD')
results = {}
with tempfile.TemporaryDirectory(prefix='cg-v055-p0-') as temp:
    for name, plated in [('missing_plated', None), ('invalid_plated', 2), ('plated_nullhole', 1)]:
        row = copy.deepcopy(smd)
        row[15] = plated
        if name == 'plated_nullhole':
            row[9] = None
        fp = Path(temp) / (name + '.epru')
        fp.write_text(json.dumps({'type':'DOCHEAD','docType':'PCB'})+'\n'+json.dumps(row)+'\n', encoding='utf-8')
        ir = parser.parse_project(fp)
        results[name] = {
            'geometry_complete': ir.get('geometry_complete'),
            'pad_hole_unknown': ir.get('stats',{}).get('pad_hole_unknown',0),
        }
        results[name]['pass'] = not results[name]['geometry_complete'] and bool(results[name]['pad_hole_unknown'])
base = {'x_mm':0.,'y_mm':0.,'diameter_mm':.3048}
span = cam.summarize_drill_files([
    {'kind':'pth','holes':[base]},
    {'kind':'pth_via','holes':[dict(base,span=[1,15]),dict(base,span=[15,16])]},
])
results['conflicting_known_spans_after_unknown'] = {**span,'pass':span.get('complete') is False}
results['same_net_offset_boundary'] = cam.classify_flying_probe(
    [{'pin_name':'CTRL_1','pin_no':1,'net':'GND','x_mil':101.,'y_mil':100.}],
    {'GND'}, {'CTRL_1':{'net':'GND','x_mil':100.,'y_mil':100.}})
passed = all(v['pass'] for v in results.values() if 'pass' in v)
print(json.dumps({'scope':'synthetic controls, not physical/EDA DRC','p0_controls_pass':passed,'results':results},ensure_ascii=False,indent=2))
sys.exit(0 if passed else 1)
