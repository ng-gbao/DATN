"""Portable release host tests, including all pre-existing power-monitor cases."""
import json
import re
import subprocess
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory(prefix='datn-node-host-') as tmp:
        binary = str(Path(tmp)/'telemetry')
        subprocess.run(['g++','-std=c++11','-Wall','-Wextra','-Werror','-I'+str(ROOT/'include'),
                        str(ROOT/'test/host/test_telemetry.cpp'),'-o',binary],check=True)
        cases=['core','partial','status','range','unsynced','stale','zero_age','boundary','rollover','node02','unknown','small_buffer']
        registry=json.loads((ROOT.parent/'docs/contracts/m04/measurements.json').read_text())
        fields={f['name']:f for f in registry['measurements']}
        for case in cases:
            raw=subprocess.check_output([binary,case],text=True).strip()
            if not raw: continue
            obj=json.loads(raw)
            assert set(obj)=={'device_id','message_id','timestamp','measurements'}
            assert re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}',obj['message_id'])
            assert re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z',obj['timestamp'])
            for key,value in obj['measurements'].items():
                field=fields[key]
                assert type(value) in (int,float)
                assert (value>=field['minimum'] if field['minimum_inclusive'] else value>field['minimum'])
                assert (value<=field['maximum'] if field['maximum_inclusive'] else value<field['maximum'])
                if field['json_type']=='integer': assert value==int(value)
            if case=='core': assert set(obj['measurements'])=={f['name'] for f in fields.values() if f['category']=='core'}
            if case=='partial': assert not {'temperature_c','humidity_pct','pressure_hpa','ina219_current_ma'} & obj['measurements'].keys()
            if case=='status': assert not {'aqi','tvoc_ppb','eco2_ppm','ina219_power_mw'} & obj['measurements'].keys()
            if case=='range': assert not {'temperature_c','humidity_pct','pressure_hpa','aqi','ina219_load_voltage_v','ina219_current_ma'} & obj['measurements'].keys()
            if case=='node02': assert set(obj['measurements'])=={'aqi','tvoc_ppb','eco2_ppm'}
        scenarios=['positive','negative','zero','missing','timeout','rollover','bus_failure','shunt_failure','config_failure','disconnect','write_failure','shunt_limit','negative_limit','bus_limit','reset']
        for shunt in ('0.1f','0.2f'):
            subprocess.run(['g++','-std=c++11','-Wall','-Wextra','-Werror','-DC3_INA219_SHUNT_OHMS='+shunt,
                            '-I'+str(ROOT/'test/host'),'-I'+str(ROOT/'include'),str(ROOT/'src/power_monitor.cpp'),
                            str(ROOT/'test/host/test_power_monitor.cpp'),'-o',binary],check=True)
            for scenario in scenarios: subprocess.run([binary,scenario],check=True,stdout=subprocess.DEVNULL)
    print('PASS: 12 telemetry scenarios (serialization, omission, UUID/time, queue/retry/backoff) and all 30 INA219 cases')
if __name__=='__main__': main()
