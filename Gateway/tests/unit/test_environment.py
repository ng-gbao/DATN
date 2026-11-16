import subprocess
import sys

def test_AT25_python_and_pip_check():
    assert sys.version_info[:3]==(3,13,5)
    result=subprocess.run([sys.executable,"-m","pip","check"],capture_output=True,text=True)
    assert result.returncode==0,result.stdout+result.stderr
