import pathlib,json,math,re,zipfile,collections,hashlib,argparse
cli=argparse.ArgumentParser(description='Compare an EasyEDA Pro native PCB with its exported drill and flying-probe CAM. Historical public fixture only; round through holes, cardinal component rotation, single PCB.')
cli.add_argument('native_pcb',type=pathlib.Path)
cli.add_argument('gerber_zip',type=pathlib.Path)
cli.add_argument('--output',type=pathlib.Path,required=True)
args=cli.parse_args()
p=args.native_pcb; zpath=args.gerber_zip; z=zipfile.ZipFile(zpath)
docs=[];cur=None;tombstones=collections.Counter()
for line in p.read_text().splitlines():
 if '||' not in line:continue
 h,b=line.split('||',1);h=json.loads(h);b=b.rstrip('|')
 if not b:tombstones[h['type']]+=1;continue
 b=json.loads(b)
 if h['type']=='DOCHEAD':
  cur={'type':b['docType'],'uuid':b.get('uuid'),'rows':[]};docs.append(cur)
 elif cur:cur['rows'].append((h,b))
pcbs=[d for d in docs if d['type']=='PCB'];assert len(pcbs)==1
pcb=pcbs[0]
def rows(doc,type):return [(h,b) for h,b in doc['rows'] if h['type']==type]
fps={d['uuid']:dict((h['id'],b) for h,b in rows(d,'PAD')) for d in docs if d['type']=='FOOTPRINT'}
comps=dict((h['id'],b) for h,b in rows(pcb,'COMPONENT'))
attrs=collections.defaultdict(dict)
for h,b in rows(pcb,'ATTR'):attrs[b['parentId']][b['key']]=b['value']
pn={}
for h,b in rows(pcb,'PAD_NET'):
 _,comp,pin,pad=json.loads(h['id']);key=(comp,pad);assert key not in pn;pn[key]=(str(pin),b['padNet'])
pads=[];expected={'component':[],'via':[],'npth':[]}
for cid,c in comps.items():
 for padid,pad in fps[attrs[cid]['Footprint']].items():
  assert (cid,padid) in pn
  pin,net=pn[cid,padid];assert pin==str(pad['num'])
  assert pad['layerId']==12 and pad['plated'] and pad['hole']['holeType']=='ROUND' and pad['hole']['width']==pad['hole']['height']
  u=pad['centerX'];v=pad['centerY']*(-1 if c['layerId']==2 else 1);r=math.radians(c['angle']);x=c['x']+u*math.cos(r)-v*math.sin(r);y=c['y']+u*math.sin(r)+v*math.cos(r)
  ref=attrs[cid]['Designator'];name=ref+'_'+pin
  pad_geo=pad['defaultPad'];row={'name':name,'x_mil':x,'y_mil':y,'diam_mil':pad['hole']['width'],'net':net,'pad_w':pad_geo['width'],'pad_h':pad_geo['height'],'pad_angle':(c['angle']+(-1 if c['layerId']==2 else 1)*pad['padAngle'])%360,'offset_xy':[pad['padOffsetX'],pad['padOffsetY']]}
  pads.append(row);expected['component'].append((name,x*.0254,y*.0254,row['diam_mil']*.0254))
assert len(pads)==len(pn)==201
for h,b in rows(pcb,'VIA'):assert b['viaType']=='NORMAL';expected['via'].append(('VIA',b['centerX']*.0254,b['centerY']*.0254,b['holeDiameter']*.0254))
for h,b in rows(pcb,'PAD'):assert b['plated']==False and b['hole']['holeType']=='ROUND';expected['npth'].append((b['num'],b['centerX']*.0254,b['centerY']*.0254,b['hole']['width']*.0254))
def parse_drl(f):
 lines=z.read(f).decode().splitlines();assert 'METRIC,LZ,0000.00000' in lines and 'G90' in lines
 diam={};result=[];tool=None
 for l in lines:
  if (m:=re.fullmatch(r'T(\d+)C(\d+\.\d+)',l)):diam[m[1]]=float(m[2])
  elif (m:=re.fullmatch(r'T(\d+)',l)):tool=m[1]
  elif (m:=re.fullmatch(r'X(-?\d+\.\d+)Y(-?\d+\.\d+)',l)):assert tool in diam;result.append((float(m[1]),float(m[2]),diam[tool]))
  elif l.startswith(('X','Y','T')):raise ValueError(l)
 return result
f_all='Drill_PTH_Through.DRL';f_via='Drill_PTH_Through_Via.DRL';f_np='Drill_NPTH_Through.DRL'
cam={f:parse_drl(f) for f in [f_all,f_via,f_np]}
def compare(exp,actual,tol=.002):
 available=set(range(len(actual)));errors=[];matched=[];missing=[];ambiguous=[]
 for ref,x,y,d in exp:
  near=[i for i in available if math.hypot(x-actual[i][0],y-actual[i][1])<=tol and abs(d-actual[i][2])<=tol]
  if not near:missing.append(ref);continue
  if len(near)>1:ambiguous.append(ref);continue
  i=near[0];available.remove(i);matched.append(i);errors.append((math.hypot(x-actual[i][0],y-actual[i][1]),abs(d-actual[i][2])))
 return {'expected':len(exp),'actual':len(actual),'matched':len(matched),'unmatched_expected':missing,'ambiguous':ambiguous,'remaining_cam_count':len(available),'max_xy_error_mm':max((x[0] for x in errors),default=None),'max_diameter_error_mm':max((x[1] for x in errors),default=None),'expected_hole_diameters_mm':dict(collections.Counter(str(round(x[3],5)) for x in exp)),'cam_tool_counts':dict(collections.Counter(str(x[2]) for x in actual))}
j=json.loads(z.read('FlyingProbeTesting.json'));assert j['lengthUnit']=='mil'
pinrows=[dict(zip(j['pins']['fields'],x)) for x in j['pins']['rows']]
group=collections.defaultdict(list)
for row in pinrows:group[row['PIN_NAME']].append(row)
identical_pairs=0;diffs=[];errs=[];werrs=[];angleerrs=[]
for pad in pads:
 a=group[pad['name']]
 if len(a)==2 and all(a[0][k]==a[1][k] for k in a[0] if k!='PIN_NO'):identical_pairs+=1
 for r in a:
  if r['NET_NAME']!=pad['net']:diffs.append([pad['name'],'net'])
  errs.append([math.hypot(r['PIN_X']-pad['x_mil'],r['PIN_Y']-pad['y_mil']),abs(r['HOLE_SIZE']-pad['diam_mil']),abs(r['HOLE_LEN']-pad['diam_mil'])])
  werrs.append(max(abs(r['PAD_SIZEX']-pad['pad_w']),abs(r['PAD_SIZEY']-pad['pad_h'])))
  angleerrs.append(abs((r['PAD_ANGLE']-pad['pad_angle']+180)%360-180))
allcmp=compare(expected['component']+expected['via'],cam[f_all]);vcmp=compare(expected['via'],cam[f_via]);ncmp=compare(expected['npth'],cam[f_np])
out={'scope':'Historical public 400x100 actual source and official CAM exported same design, not current 72x92 or manufactured board.', 'source_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'cam_zip_sha256':hashlib.sha256(zpath.read_bytes()).hexdigest(),'components':len(comps),'physical_component_pads':len(pads),'pad_net_records':len(pn),'native_PTH_Through_expected_components_plus_vias':allcmp,'native_PTH_Through_Via_expected_vias_only':vcmp,'native_NPTH_Through_expected_npads_only':ncmp,'PTH_via_file_is_subset_of_PTH_Through':all(v in cam[f_all] for v in cam[f_via]),'PTH_all_distinct':len(set(cam[f_all])),'via_distinct':len(set(cam[f_via])),'NPTH_distinct':len(set(cam[f_np])),'unique_total_drill_locations':len(set(cam[f_all]+cam[f_np])),'flying_probe':{'rows':len(pinrows),'unique_pin_names':len(group),'identical_pairs_excluding_row_number':identical_pairs,'actual_all_layer_distribution':dict(collections.Counter(x['LAYER'] for x in pinrows)),'net_mismatch_rows':diffs,'max_xy_error_mil':max(x[0] for x in errs),'max_hole_size_error_mil':max(x[1] for x in errs),'max_hole_length_error_mil':max(x[2] for x in errs),'pad_width_height_max_error_mil':max(werrs),'pad_angle_max_error_deg':max(angleerrs),'native_max_pad_offset_mil':max(math.hypot(*x['offset_xy']) for x in pads)},'tolerance_mm':.002}

nonempty=[p for p in pads if p['net']]
empty=[p for p in pads if not p['net']]
declared=[json.loads(h['id'])[1] for h,b in rows(pcb,'NET')]
gen=[group[p['name']][0]['NET_NAME'] for p in empty]
out['flying_probe'].update({'nonempty_native_pin_nets_exact':sum(group[p['name']][0]['NET_NAME']==p['net'] for p in nonempty),'native_nonempty_pin_nets':len(nonempty),'native_empty_pin_nets':len(empty),'empty_nets_exported_unique_NET_n':len(set(gen)),'empty_generated_range':sorted(gen,key=lambda x:int(x.split('_')[1])),'generated_names_present_in_native_declared_nets':sorted(set(gen)&set(declared)),'empty_exported_net_unique_pin_name_counts':dict(collections.Counter(group[p['name']][0]['NET_NAME'] for p in empty))})
out['flying_probe'].pop('net_mismatch_rows')
out['flying_probe']['raw_net_name_comparison_mismatch_rows']=len(diffs)
out['flying_probe']['raw_net_name_comparison_mismatch_unique_pins']=len(set(x[0] for x in diffs))
out['flying_probe']['nonempty_net_mismatch_count']=sum(group[p['name']][0]['NET_NAME']!=p['net'] for p in nonempty)
out['source_tombstones_ignored']=dict(tombstones)
out['comparison_checks']={'all_pad_keys_join_unique':len(pads)==len(pn)==201,'all_219_PTH_match_bijective':allcmp['matched']==219,'all_18_via_match_bijective':vcmp['matched']==18,'all_6_np_match_bijective':ncmp['matched']==6}
p=expected['component']+expected['via'];c=cam[f_all]
for name,exp,act in [('omit_one',p[:-1],c),('wrong_unit_0_1mil',[(n,x/10,y/10,d/10) for n,x,y,d in p],c),('via_only',p,cam[f_via]),('hole_diameter_plus_0_02mm',[(n,x,y,d+.02) for n,x,y,d in p],c)]:
 r=compare(exp,act);out.setdefault('negative_controls',{})[name]={k:r[k] for k in ['expected','actual','matched','remaining_cam_count']};out['negative_controls'][name]['unmatched_expected_count']=len(r['unmatched_expected'])
args.output.write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
print(json.dumps(out,indent=2))
