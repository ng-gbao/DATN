"""Actual Wi-Fi manager decisions/main loop with all I/O mocked; no network operations."""
import contextlib,copy,hashlib,importlib.util,io,json,subprocess,sys,tempfile,time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.dont_write_bytecode=True
source = (Path(sys.argv[1]) if len(sys.argv) > 1
          else Path(__file__).resolve().parents[1] / 'scripts' / 'datn-wifi-manager.py')
source_bytes = source.read_bytes()
results = {}
class EndSimulation(BaseException):pass
A='11111111-1111-4111-8111-111111111111';B='22222222-2222-4222-8222-222222222222'
mac={'A':'02:00:00:00:00:01','B':'02:00:00:00:00:02'};uid={'A':A,'B':B};ssid={'A':'Ha Linh','B':'orenjikun'};channel={'A':5,'B':6}
def sta(name):return None if name is None else dict(uuid=uid[name],bssid=mac[name],channel=channel[name])
with tempfile.TemporaryDirectory(prefix='datn-p08-logic-') as tmp:
 file=Path(tmp)/'manager.py';file.write_bytes(source_bytes)
 def simulate(label,frames,priorities=(100,100),initial='A',outcomes=None):
  spec=importlib.util.spec_from_file_location('wifi_'+label,file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
  state={'index':0,'sta':sta(initial)};decisions=[];connects=[];sleeps=[];nm_calls=[];ap_sync=[];answers=list(outcomes or [])
  actual_decide=m.decide
  def monotonic():
   return frame()['time'] + state.get('connect_seconds', 0)
  def frame():return frames[state['index']]
  def nmcli(*args):
   nm_calls.append(list(args))
   if args==('-f','UUID,TYPE','connection','show'):return A+':802-11-wireless\n'+B+':802-11-wireless'
   if len(args)==6 and args[0]=='-g' and args[2:5]==('connection','show','uuid'):
    name='A' if args[5]==A else 'B';values={'connection.interface-name':'wlan0','802-11-wireless.mode':'infrastructure','802-11-wireless.ssid':ssid[name],'connection.autoconnect-priority':str(priorities[0 if name=='A' else 1]),'802-11-wireless.bssid':''}
    return values[args[1]]
   if args==('-f','BSSID,CHAN,SIGNAL,SSID','device','wifi','list','ifname','wlan0','--rescan','yes'):
    return '\n'.join(mac[name]+':'+str(channel[name])+':'+str(signal)+':'+ssid[name] for name,signal in frame()['signals'].items())
   raise AssertionError('Unexpected NM interface call; no real command executed')
  def decide(items,current):
   action,target=actual_decide(items,current);decisions.append(dict(time=frame()['time'],current=copy.deepcopy(current),candidates=copy.deepcopy(items),action=action,target=copy.deepcopy(target)));return action,target
  def connect(target,previous):
   success=answers.pop(0) if answers else True;connects.append(dict(time=frame()['time'],target=copy.deepcopy(target),previous=copy.deepcopy(previous),success=success))
   state['connect_seconds']=frame().get('connect_seconds',0)
   connects[-1]['completed_at']=monotonic()
   if success:state['sta']=dict(uuid=target['uuid'],bssid=target['bssid'],channel=target['channel'])
   return success
  def sleep(seconds):
   assert seconds==m.SCAN_INTERVAL;sleeps.append(seconds);state['index']+=1
   if state['index']>=len(frames):raise EndSimulation
   state['connect_seconds']=0
   if 'link' in frame():state['sta']=sta(frame()['link'])
  def forbidden(*args,**kwargs):raise AssertionError('External operation blocked by test sandbox')
  m.nmcli=nmcli;m.output=forbidden;m.run=forbidden;m.sta_status=lambda:copy.deepcopy(state['sta']);m.sync_ap=lambda current:ap_sync.append(copy.deepcopy(current));m.connect=connect;m.decide=decide;m.time=SimpleNamespace(monotonic=monotonic,sleep=sleep)
  captured=io.StringIO()
  with patch('sys.argv',['isolated-wifi-manager','--run']),contextlib.redirect_stdout(captured):
   try:m.main()
   except EndSimulation:pass
  return dict(label=label,frames=frames,priorities=priorities,initial=initial,decisions=decisions,connects=connects,requested_scan_sleeps=sleeps,nmcli_fixture_calls=len(nm_calls),ap_sync_calls_mocked=len(ap_sync),stdout=captured.getvalue(),real_network_operations=0,constants=dict(SCAN_INTERVAL=m.SCAN_INTERVAL,SIGNAL_MARGIN=m.SIGNAL_MARGIN,SWITCH_DELAY=m.SWITCH_DELAY,FAILURE_DELAY=m.FAILURE_DELAY,SUCCESS_COOLDOWN=getattr(m,"SUCCESS_COOLDOWN",None)))
 def frames(times,signals):return [dict(time=t,signals=signals) for t in times]
 def test(tid,fn):
  start=time.monotonic()
  try:actual=fn();status=actual.pop('_status','PASS')
  except Exception as e:actual={'failure':type(e).__name__+': '+str(e)};status='FAIL'
  results[tid]=dict(status=status,duration_seconds=time.monotonic()-start,actual=actual)
 def wm03():
  cold=simulate('priority_cold',frames([0],{'A':90,'B':30}),priorities=(50,100),initial=None);assert [(c['time'],c['target']['uuid']) for c in cold['connects']]==[(0,B)]
  active=simulate('priority_active',frames([0,29.999,30],{'A':90,'B':30}),priorities=(50,100));assert [(c['time'],c['target']['uuid']) for c in active['connects']]==[(30,B)]
  return dict(disconnected=cold,connected=active,policy='Higher priority wins despite weaker signal; switching from active network still requires candidate hold.')
 test('WM-03',wm03)
 def wm04():
  cold=simulate('signal_cold',frames([0],{'A':40,'B':75}),initial=None);assert cold['connects'][0]['target']['uuid']==B
  below=simulate('stable_small_gain',frames([0,30,60],{'A':60,'B':65}));assert not below['connects'] and all(d['action']=='KEEP' for d in below['decisions'])
  best=simulate('stable_best',frames([0,30],{'A':80,'B':60}));assert not best['connects']
  above=simulate('stable_large_gain',frames([0,15,30],{'A':60,'B':80}));assert [(c['time'],c['target']['uuid']) for c in above['connects']]==[(30,B)]
  return dict(disconnected_strongest=cold,stable_small_gain=below,stable_best=best,sustained_large_gain=above)
 test('WM-04',wm04)
 def wm05():
  below=simulate('below_H',frames([0,30,60],{'A':60,'B':69}));assert not below['connects']
  exact=simulate('exact_H',frames([0,29.999,30],{'A':60,'B':70}));assert [c['time'] for c in exact['connects']]==[30]
  short=simulate('above_H_short',frames([0,29.999],{'A':60,'B':71}));assert not short['connects']
  held=simulate('above_H_held',frames([0,30],{'A':60,'B':71}));assert [c['time'] for c in held['connects']]==[30]
  reset=simulate('hold_reset',[dict(time=t,signals={'A':60,'B':sig}) for t,sig in ((0,80),(15,65),(30,80),(59.999,80),(60,80))]);assert [c['time'] for c in reset['connects']]==[60]
  return dict(H=10,D_seconds=30,signal_units='NetworkManager SIGNAL percentage points, not dBm',below=below,exact=exact,above_short=short,above_held=held,hold_reset=reset)
 test('WM-05',wm05)
 def attempts(trace):
  return [(c['time'],c['target']['uuid'],c['success']) for c in trace['connects']]

 def timeline(*observations):
  return [dict(time=t,signals=signals,**details) for t,signals,details in observations]

 def selection_unavailable():
  preferred=simulate('preferred_only',frames([0],{'A':70}),initial=None)
  alternate=simulate('alternate_only',frames([0],{'B':45}),initial=None)
  unavailable=simulate('none_visible',frames([0,15,30],{}),initial=None)
  assert attempts(preferred)==[(0,A,True)]
  assert attempts(alternate)==[(0,B,True)]
  assert not attempts(unavailable)
  assert all(d['action']=='OFFLINE' for d in unavailable['decisions'])
  return dict(preferred=preferred,alternate=alternate,unavailable=unavailable)
 test('WM-A',selection_unavailable)

 def threshold_fluctuation():
  signals=[(0,69),(15,71),(30,69),(45,70),(60,69),(75,71),(90,71),(105,71)]
  trace=simulate('threshold_fluctuation',[dict(time=t,signals={'A':60,'B':b}) for t,b in signals])
  assert attempts(trace)==[(105,B,True)], attempts(trace)
  return trace
 test('WM-C',threshold_fluctuation)

 def cooldown_switch():
  stay={'A':50,'B':80}
  reverse={'A':90,'B':50}
  trace=simulate('cooldown_switch',timeline(
   (0,stay,{}),(15,stay,{}),(30,stay,{}),
   (30.125,reverse,{}),(60.125,reverse,{}),(89.875,reverse,{}),(90,reverse,{}),
   (91,stay,{}),(121,stay,{}),(149.875,stay,{}),(150,stay,{})))
  assert attempts(trace)==[(30,B,True),(90,A,True),(150,B,True)], attempts(trace)
  assert trace['constants']==dict(SCAN_INTERVAL=15,SIGNAL_MARGIN=10,SWITCH_DELAY=30,FAILURE_DELAY=60,SUCCESS_COOLDOWN=60)
  return trace
 test('CD-01 successive switches and expiry equality',cooldown_switch)

 def completion_clock():
  a={'A':82,'B':50}
  b={'A':50,'B':82}
  trace=simulate('cooldown_after_connection_completion',timeline(
   (0,a,{'connect_seconds':8}),(10,b,{}),(40,b,{}),(60,b,{}),(67.875,b,{}),(68,b,{})),initial=None)
  assert attempts(trace)==[(0,A,True),(68,B,True)], attempts(trace)
  assert trace['connects'][0]['completed_at']==8
  return trace
 test('CD-02 cooldown starts on completion',completion_clock)

 def hold_after_expiry():
  a={'A':82,'B':50}
  b={'A':50,'B':82}
  trace=simulate('late_candidate_hold',timeline(
   (0,a,{}),(45,b,{}),(59,a,{}),(60,b,{}),(89.875,b,{}),(90,b,{})),initial=None)
  assert attempts(trace)==[(0,A,True),(90,B,True)], attempts(trace)
  return trace
 test('CD-03 candidate hold must also expire',hold_after_expiry)

 def emergency_connect():
  a={'A':82,'B':50}
  trace=simulate('confirmed_disconnect',timeline(
   (0,a,{}),(15,{'B':75},{}),(30,{'B':75},{'link':None}),
   (31,a,{}),(61,a,{}),(89.875,a,{}),(90,a,{})),initial=None)
  decisions={d['time']:d['action'] for d in trace['decisions']}
  assert decisions[15]=='HOLD' and decisions[30]=='CONNECT'
  assert attempts(trace)==[(0,A,True),(30,B,True),(90,A,True)], attempts(trace)
  return trace
 test('CD-04 emergency bypass and cooldown re-arm',emergency_connect)

 def failure_backoff():
  signals={'A':50,'B':80}
  trace=simulate('failed_connection_completion',timeline(
   (0,signals,{}),(30,signals,{'connect_seconds':5}),(35,signals,{}),
   (94.875,signals,{}),(95,signals,{}),(124.875,signals,{}),(125,signals,{})),
   outcomes=[False,True])
  decisions={d['time']:d['action'] for d in trace['decisions']}
  assert attempts(trace)==[(30,B,False),(125,B,True)], attempts(trace)
  assert trace['connects'][0]['completed_at']==35
  assert decisions[35]==decisions[94.875]=='KEEP' and decisions[95]=='SWITCH'
  return trace
 test('CD-05 failure backoff and fresh stability hold',failure_backoff)

 def new_process():
  original=simulate('preceding_process',frames([0,30],{'A':50,'B':82}))
  restarted=simulate('after_process_restart',frames([35,64.875,65],{'A':82,'B':50}),initial='B')
  assert attempts(original)==[(30,B,True)] and attempts(restarted)==[(65,A,True)]
  return dict(preceding_process=original,after_restart=restarted)
 test('CD-06 cooldown state discarded at restart',new_process)

 def connection_rollback():
  spec=importlib.util.spec_from_file_location('wifi_rollback',file)
  m=importlib.util.module_from_spec(spec)
  spec.loader.exec_module(m)
  commands=[]
  def run(*args,**kwargs):
   commands.append(dict(args=list(args),kwargs=kwargs))
   if B in args:
    raise subprocess.CalledProcessError(1,args)
   return 0
  m.run=run
  capture=io.StringIO()
  with contextlib.redirect_stdout(capture):
   connected=m.connect(dict(sta('B'),ssid=ssid['B']),sta('A'))
  assert not connected
  assert commands==[
   dict(args=['systemctl','stop','hostapd'],kwargs={}),
   dict(args=['nmcli','-w','15','device','disconnect','wlan0'],kwargs={'check':False}),
   dict(args=['nmcli','-w','40','connection','up','uuid',B,'ifname','wlan0','ap',mac['B']],kwargs={}),
   dict(args=['nmcli','-w','15','device','disconnect','wlan0'],kwargs={'check':False}),
   dict(args=['nmcli','-w','40','connection','up','uuid',A,'ifname','wlan0'],kwargs={}),
   dict(args=['systemctl','start','hostapd'],kwargs={}),
  ]
  return dict(commands=commands,stdout=capture.getvalue(),connected=connected)
 test('CD-07 failed activation rollback and AP restoration',connection_rollback)
print(json.dumps(dict(source_sha256=hashlib.sha256(source_bytes).hexdigest(),execution='Actual saved_profiles/scan_wifi/candidates/decide/main code; all command/AP/connect/time effects replaced in the temporary process',real_network_operations=0,results=results),indent=2))
if any(case["status"] != "PASS" for case in results.values()):
 sys.exit(1)
