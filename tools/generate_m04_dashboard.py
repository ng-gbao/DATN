"""Generate additive device-selectable telemetry dashboard from the approved registry."""
import argparse
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DS={'type':'influxdb','uid':'thesis-influx'}

def generated():
    registry=json.loads((ROOT/'docs/contracts/m04/measurements.json').read_text())
    fields=registry['measurements']
    selected=[f for f in fields if f['category']=='core' or f['name'] in ('bme280_temperature_calibrated_c','aht2x_temperature_calibrated_c')]
    units={'degC':'celsius','%RH':'percent','hPa':'pressurehpa','V':'volt','mA':'suffix:mA','mW':'suffix:mW','ppb':'conppb','ppm':'ppm','index':'short'}
    panels=[]
    base='from(bucket: v.defaultBucket)\n  |> range(start: v.timeRangeStart, stop: v.timeRangeStop)\n  |> filter(fn: (r) => r._measurement == "telemetry" and r.device_id == "${device}")'
    def panel(title,kind,query,x,y,w,h,unit='short',description=''):
        p={'id':len(panels)+1,'title':title,'type':kind,'gridPos':{'x':x,'y':y,'w':w,'h':h},'datasource':DS,'description':description,'targets':[{'refId':'A','datasource':DS,'query':query}],'fieldConfig':{'defaults':{'unit':unit,'noValue':'No reading in selected window','thresholds':{'mode':'absolute','steps':[{'color':'blue','value':None}]}},'overrides':[]},'options':{}}
        if kind=='stat':p['options']={'reduceOptions':{'calcs':['lastNotNull'],'fields':'','values':False},'colorMode':'value','graphMode':'none'}
        if kind=='timeseries':
            p['options']={'legend':{'displayMode':'list','placement':'bottom'},'tooltip':{'mode':'multi'}}
            p['fieldConfig']['defaults']['displayName']=title
            p['fieldConfig']['defaults']['custom']={'spanNulls':False,'showPoints':'auto'}
        if kind=='table':p['options']={'showHeader':True};p['fieldConfig']['defaults'].pop('unit')
        panels.append(p)
    for i,f in enumerate(selected):
        key=f['name']; title=key.replace('_',' ')
        if key in ('temperature_c','aht2x_temperature_c'):title=('BME280' if key=='temperature_c' else 'AHT2x')+' raw temperature'
        if key.startswith('ina219'):title='INA219 peripheral rail · '+key.removeprefix('ina219_').replace('_',' ')
        query=base+'\n  |> filter(fn: (r) => r._field == '+json.dumps(key)+')\n  |> group(columns: ["device_id", "_field"])'
        unit=units[f['unit']]
        panel(title,'stat',query+'\n  |> last()',i%3*8,i//3*4,8,4,unit,'Latest available field in selected event-time window; missing/stale physical readings are omitted by producer, never zero-filled. Raw and calibrated temperatures are distinct. INA219 is not whole-board consumption.')
        panel(title+' history','timeseries',query+'\n  |> aggregateWindow(every: v.windowPeriod, fn: '+('last' if key=='aqi' else 'mean')+', createEmpty: false)',i%3*8,20+i//3*6,8,6,unit,'Original source event time. Message-ID tags grouped before windowing. AQI uses last, physical values mean. No network/security events are inferred.')
    for i,integral in enumerate((True,False)):
        names=[f['name'] for f in fields if f not in selected and (f['influx_type']=='integer')==integral]
        q=base+'\n  |> filter(fn: (r) => contains(value: r._field, set: '+json.dumps(names)+'))\n  |> group(columns: ["_field"])\n  |> last()\n  |> group(columns: [])\n  |> keep(columns: ["_time", "_field", "_value", "device_id"])'
        panel('Sensor availability, status and sample-age diagnostics' if integral else 'Calibration offsets and peripheral supply/shunt readings','table',q,i*12,50,12,8,description='Latest available diagnostics per field. Presence is not successful sampling. Ages are source-provided group ages, not network latency. Unknown/absent diagnostics stay missing. Environmental age budget6000ms; power2000ms. Offsets remain separate from raw/calibrated temperatures.')
    return {'uid':'m04-telemetry','title':'M04 · Core sensors and diagnostics','schemaVersion':41,'version':1,'editable':False,'timezone':'utc','refresh':'10s','time':{'from':'now-15m','to':'now'},'tags':['thesis','m04'],'panels':panels,'annotations':{'list':[]},'templating':{'list':[{'name':'device','label':'Registered device','type':'custom','query':'node_01,node_02','multi':False,'includeAll':False,'current':{'text':'node_01','value':'node_01'},'options':[{'text':'node_01','value':'node_01','selected':True},{'text':'node_02','value':'node_02','selected':False}]}]}}

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');args=parser.parse_args()
    path=ROOT/'Server/grafana/dashboards/m04.json';data=json.dumps(generated(),indent=2,ensure_ascii=False)+'\n'
    if args.check:
        if not path.exists() or path.read_text()!=data:raise SystemExit('M04 dashboard drift')
    else:path.write_text(data)
if __name__=='__main__':main()
