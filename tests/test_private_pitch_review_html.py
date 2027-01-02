"""HTML projection safety. No risk/geometry assertions are promoted."""
import copy
from html.parser import HTMLParser
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import eprj3_parser as E
import package_pitch as P
import pitch_review as R
import html_report as H


class Rows(HTMLParser):
    def __init__(self, body):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.details = 0
        self.bad = []
        self.feed(body)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ('script', 'iframe', 'img', 'object', 'embed'):
            self.bad.append((tag, a))
        if any(k.startswith('on') or k == 'src' for k in a):
            self.bad.append((tag, a))
        if tag == 'details':
            self.details += 1
            assert 'open' not in a
        if tag == 'tr' and 'data-finding-index' in a:
            self.rows.append(int(a['data-finding-index']))


def fixture(evil=False, separate=False):
    malicious = '</summary><img src="x" onerror="alert(1)"><script>x</script> &'
    name = malicious if evil else 'PROJECT'
    board = malicious + ' B' if evil else 'BOARD'
    fp_doc = malicious + ' F' if evil else 'FOOTPRINT1'
    fid = malicious + ' ID' if evil else 'FP-1'
    lib_name = malicious + ' L' if evil else 'Same library label'
    q = P.estimate_package_pitch([{'num': '1', 'x':0, 'y':0},
                                  {'num':'2', 'x':50, 'y':0}])
    assert q['status'] == 'unknown'
    figs = [{'id':fid, 'document':fp_doc, 'name':lib_name,
             'status':'extracted','package_pitch_candidate':q}]
    dl = [{'kind':'pcb', 'path':board}, {'kind':'blob','path':fp_doc}]
    cc = []
    for i in range(2):
        if separate and i:
            fid += '2'
            fp_doc += '2'
            figs.append(dict(figs[0],id=fid,document=fp_doc))
            dl.append({'kind':'blob','path':fp_doc})
        cc.append({'document':board,'id':(malicious+' instance'+str(i)) if evil else f'e{i}',
                   'doc_kind':'pcb','designator':(malicious+' '+str(i)) if evil else f'U{i}',
                   'footprint':fid,'footprint_ref':fid,'footprint_name':None,
                   'footprint_join_status':'candidate_unverified',
                   'attributes':{},'device_name':None})
    ir={'project':{'name':name},'board':dict.fromkeys(
        ['width_mm','height_mm','layers','solder_mask','surface_finish','via_in_pad']),
        'components':cc,'documents':dl,'footprints':figs}
    b=E.board_to_check_input(ir)
    f=[P.candidate_finding(c['package_pitch_candidate'],None,c['name'])
       for c in b['components']]
    return ir,b,f


def assert_rows(f, ir=None, board=None, groups=0):
    original=copy.deepcopy(f)
    h=H.render_html(f,meta={'name':'Report'},ir=ir,checked_board=board)
    parsed=Rows(h)
    assert sorted(parsed.rows)==list(range(len(f)))
    assert len(parsed.rows)==len(f)
    assert parsed.details==groups
    assert not parsed.bad
    assert f==original
    return h


def test_exact_source_group_is_expandable_and_escapes_every_field():
    ir,b,f=fixture(evil=True)
    g,=R.review_units(f,ir,b).values()
    assert g['indices']==[0,1]
    assert len(g['members'])==2
    for i,v in g['members'].items():
        assert v[0]['component_id']==ir['components'][i]['id']
    body=assert_rows(f,ir,b,1)
    assert '原始灰灯 <strong>2 条</strong>' in body
    assert '同库审查视图 <strong>1 项</strong>' in body
    assert '&lt;script&gt;x&lt;/script&gt;' in body
    assert '&lt;img src=&quot;x&quot; onerror=&quot;alert(1)&quot;&gt;' in body
    assert '<script>x</script>' not in body


def test_missing_identity_and_unverified_json_never_fold():
    ir,b,f=fixture()
    assert_rows(f)
    bad_b=copy.deepcopy(b);bad_b['components'][0]['name']='BAD'
    assert_rows(f,ir,bad_b)
    bad_ir=copy.deepcopy(ir)
    for c in bad_ir['components']:
        c['footprint_ref']=None
        c['footprint_name']='Same library label'
    assert_rows(f,bad_ir,E.board_to_check_input(bad_ir))


def test_same_name_and_same_geometry_different_library_ids_stay_separate():
    ir,b,f=fixture(separate=True)
    assert len(R.review_units(f,ir,b))==2
    assert_rows(f,ir,b,2)


def test_repeated_finding_or_distinct_text_stays_visible_unmerged():
    ir,b,f=fixture()
    a=f+[copy.deepcopy(f[0])]
    g,=R.review_units(a,ir,b).values()
    assert g['indices']==[1]
    assert_rows(a,ir,b,1)
    f[0]['detail']+=' tampered text'
    g,=R.review_units(f,ir,b).values()
    assert g['indices']==[1]
    assert_rows(f,ir,b,1)


def test_same_doc_duplicate_component_identity_rejects_membership():
    ir,b,f=fixture()
    ir['components'].append(copy.deepcopy(ir['components'][0]))
    g,=R.review_units(f,ir,E.board_to_check_input(ir)).values()
    assert g['indices']==[1]
    assert_rows(f,ir,E.board_to_check_input(ir),1)


def test_real_multiboard_ref_conflict_not_folded():
    ir,_,_=fixture(separate=True)
    ir['documents'].append({'kind':'pcb','path':'BOARD2'})
    ir['components'][1]['document']='BOARD2'
    ir['components'][1]['designator']=ir['components'][0]['designator']
    b=E.board_to_check_input(ir)
    c,=b['components']
    assert 'ambiguous_pcb_footprint' in c['package_pitch_candidate']['unknown_reasons']
    f=[P.candidate_finding(c['package_pitch_candidate'],None,c['name'])]
    assert_rows(f,ir,b,0)
