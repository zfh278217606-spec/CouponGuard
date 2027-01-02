"""Private candidate tests: legacy project Device default is advisory only."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as E
import mcp_server as M

ORIG = next((ROOT / 'benchmark/samples').rglob('ProPrj_Origin.epro'))
DOC = 'PCB/1c31b3c52f010a2b759ef6cfcef05254.epcb'
CID = 'e189'
DEVICE = '7ea3397142a53f79'
FP = 'c4f4ab7c0115bccd'
OTHER_REAL = None
RULE = "IR-DEVICE-FOOTPRINT-DEFAULT-DIFFERS"
DIFF = "legacy_device_footprint_default_differences"


class TestLegacyDeviceDefault(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.z = zipfile.ZipFile(ORIG)
        cls.meta = json.loads(cls.z.read('project.json'))
        cls.rows = [json.loads(s) for s in cls.z.read(DOC).decode().splitlines()]
        cls.raw = E.parse_project(ORIG)
        cls.orig_comp = cls.component(cls.raw)
        cls.other_real = next(c['footprint_ref'] for c in cls.raw['components']
                              if c['doc_kind']=='pcb' and c['document']!=DOC
                              and c['designator']=='U8')
        assert cls.other_real != FP
        assert cls.orig_comp['footprint_ref'] == FP
        assert cls.meta['devices'][DEVICE]['attributes']['Footprint'] == FP

    @classmethod
    def tearDownClass(cls):
        cls.z.close()

    @staticmethod
    def component(ir):
        return next(c for c in ir['components']
                    if c['doc_kind']=='pcb' and c['document']==DOC
                    and c['id']==CID)

    def fixture(self, target, *, default=None, edit=None,
                duplicate=False, second=False, delete=False, invalid=False,
                root_meta=True):
        newmeta = copy.deepcopy(self.meta)
        d = newmeta['devices'][DEVICE]['attributes']
        if delete:
            d.pop('Footprint',None)
        elif default is not None:
            d['Footprint'] = default
        if invalid:
            d['Footprint'] = True
        content = json.dumps(newmeta, ensure_ascii=False).encode('utf8')
        newrows = copy.deepcopy(self.rows)
        if edit:
            newrows=edit(newrows)
        data = ('\n'.join(json.dumps(r, ensure_ascii=False)for r in newrows)
                +'\n').encode()
        with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as out:
            for name in self.z.namelist():
                if name=='project.json' and not root_meta:
                    continue
                out.writestr(name, data if name==DOC else content
                             if name=='project.json' else self.z.read(name))
            if duplicate:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore',UserWarning)
                    out.writestr('project.json', self.z.read('project.json'))
            if second:
                out.writestr('other/project.json', self.z.read('project.json'))

    def assert_gray(self, ir, requested_default):
        records = ir[DIFF]
        self.assertEqual({r["component_id"] for r in records}, {"e189","e193","e197","e201"})
        record = next(r for r in records if r["component_id"] == CID)
        self.assertEqual(record, {
            "document":DOC,"component_id":CID,"designator":"U8",
            "device_ref":DEVICE,"explicit_pcb_footprint_ref":FP,
            "project_device_default_footprint_ref":requested_default,
            "metadata_source":"project.json","status":"unknown",
            "reason":"explicit_pcb_vs_project_device_default",
            "candidate_only":True})
        self.assertEqual(ir["stats"][DIFF], 4)
        self.assertEqual(self.component(ir), self.orig_comp)
        self.assertEqual(ir["footprints"], self.raw["footprints"])
        self.assertEqual(ir["footprint_instance_pad_bindings"],
                         self.raw["footprint_instance_pad_bindings"])
        self.assertEqual(ir["geometry_complete"],False)
        # Presence of the diagnostic must not remove actual cross-board ambiguity.
        self.assertEqual(E.board_to_check_input(ir)["components"],
                         E.board_to_check_input(self.raw)["components"])
        f=E.legacy_device_footprint_default_finding(ir)
        self.assertEqual((f['rule_id'], f['level']), (RULE,'unknown'))

    def assert_no_diagnostic(self, ir):
        self.assertFalse(DIFF in ir, ir.get(DIFF))
        self.assertIsNone(E.legacy_device_footprint_default_finding(ir))

    def test_real_original_171_and_cross_board_ambiguity(self):
        self.assertEqual(hashlib.sha256(ORIG.read_bytes()).hexdigest(),
                         '74c10524541cc2a24728b5d4127629f433a344ac48e8ce2f5309788952d148dc')
        self.assert_no_diagnostic(self.raw)
        parts=[c for c in self.raw['components'] if c['doc_kind']=='pcb']
        self.assertEqual(len(parts),171)
        self.assertEqual(len(self.raw['footprints']),85)
        self.assertEqual(sum(c['footprint_join_status']=='candidate_unverified'
                             for c in parts),166)
        pcb=E.board_to_check_input(dict(self.raw,components=parts))
        pitch=[c['package_pitch_candidate'] for c in pcb['components']
               if 'package_pitch_candidate' in c]
        self.assertEqual(sum('ambiguous_pcb_footprint' in c['unknown_reasons']
                             for c in pitch),27)
        self.assertFalse(any(c['feeds_smt'] or c['min_center_spacing_mm'] is not None
                             for c in pitch))

    def test_real_mutated_defaults_four_entrances(self):
        def cli(*cmd):
            p=subprocess.run([sys.executable,*map(str,cmd)],cwd=ROOT,
                             capture_output=True,text=True,timeout=90)
            self.assertEqual(p.returncode,3,p.stderr)
            return json.loads(p.stdout[p.stdout.rindex('\n{')+1:])
        with tempfile.TemporaryDirectory() as tmp:
            td=Path(tmp)
            for j,default in enumerate((self.other_real,'deadbeefdeadbeef')):
                with self.subTest(default=default):
                    f=td/f'mutation{j}.epro'
                    self.fixture(f,default=default)
                    ir=E.parse_project(f)
                    self.assert_gray(ir,default)
                    old,pyz=[cli(ROOT/cmd,f,'--json')for cmd
                             in ('couponguard.py','dist/couponguard.pyz')]
                    direct=M._call_check_board({'path':str(f)},ROOT/'rules.toml',
                                                allowed_roots=[td])
                    req={'jsonrpc':'2.0','id':1,'method':'tools/call',
                         'params':{'name':'check_board','arguments':{'path':str(f)}}}
                    rpc=subprocess.run([sys.executable,str(ROOT/'mcp_server.py'),
                                        '--allow-root',str(td)],
                                       input=json.dumps(req)+'\n', text=True,
                                       capture_output=True,timeout=90)
                    self.assertEqual(rpc.returncode,0,rpc.stderr)
                    stdio=json.loads(rpc.stdout)['result']
                    for d in (direct,stdio):
                        self.assertFalse(d.get('isError'))
                    r=[old,pyz]+[json.loads(x['content'][0]['text'])
                                 for x in (direct,stdio)]
                    for x in r:
                        match=[q for q in x['findings']if q['rule_id']==RULE]
                        self.assertEqual(len(match),1)
                        self.assertEqual(match[0]['level'],'unknown')
                        self.assertEqual(x['findings'],r[0]['findings'])
                        self.assertEqual(x['extraction'],r[0]['extraction'])

    def test_no_guess_on_missing_invalid_or_ambiguous_metadata(self):
        def modify_attr(rows,key,action):
            rid=next(i for i,r in enumerate(rows) if r[0]=='ATTR'
                     and len(r)>8 and r[3]==CID and r[7]==key)
            r=rows[rid]
            if action=='delete':
                del rows[rid]
            elif action=='duplicate':
                new=copy.deepcopy(r)
                new[1]='e9999999'
                rows.insert(rid+1,new)
            elif action=='contradict':
                new=copy.deepcopy(r)
                new[1]='e9999999'
                new[8]='ffffffffffffffff'
                rows.insert(rid+1,new)
            return rows
        cases={
            'same':{'default':FP},
            'same_case_variant':{'default':FP.upper()},
            'absent_default':{'delete':True},
            'invalid_default':{'invalid':True},
            'named_default':{'default':'Not a hex identifier'},
            'no_project':{'root_meta':False},
            'duplicate_root_project':{'duplicate':True},
            'two_project_metadata':{'second':True},
        }
        for key in ('Footprint','Device'):
            for action in ('delete','duplicate','contradict'):
                cases[f'{key}_{action}']={
                    'edit':lambda rows,k=key,a=action:modify_attr(rows,k,a)}
        with tempfile.TemporaryDirectory() as tmp:
            for name,args in cases.items():
                with self.subTest(name=name):
                    f=Path(tmp)/(name+'.epro')
                    opts={'default':self.other_real,**args}
                    self.fixture(f,**opts)
                    ir = E.parse_project(f)
                    if name.startswith(("Device_", "Footprint_")):
                        self.assertEqual({r["component_id"] for r in ir[DIFF]},
                                         {"e193", "e197", "e201"})
                    else:
                        self.assert_no_diagnostic(ir)


if __name__=='__main__':
    unittest.main(verbosity=2)
