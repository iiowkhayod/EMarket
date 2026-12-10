import argparse
from collections import Counter
import subprocess
import importlib,sys,types
from pathlib import Path

parser = argparse.ArgumentParser(description="Compare migrated rules to a local pinned KHunter checkout")
parser.add_argument("reference", type=Path)
args = parser.parse_args()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
import test_technical_signals as fixtures
from technical_signals import CATALOG,COMMIT,evaluate,prepare_frame,history_window
root=args.reference.resolve()
assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'], text=True).strip() == COMMIT
sys.path.insert(0,str(root))
package=types.ModuleType('trading')
package.__path__=[str(root/'trading')]
sys.modules['trading']=package
with_cases=[fixtures.series(),fixtures.resistance()]
sessions,bars=fixtures.series()
for i in range(-6,0):bars[i]=(sessions[i],9.8,9.8,9.8,9.8,80)
bars[-1]=(sessions[-1],9.8,10.5,9.8,10.5,250)
with_cases.append((sessions,bars))
out=Counter()
for sessions,bars in with_cases:
 frame=prepare_frame(bars,sessions)
 for rule in CATALOG.values():
  if rule['blocked']:continue
  vendored=evaluate(rule['id'],frame,sessions,'600001','测试股份')
  upstream=getattr(importlib.import_module('strategy.'+rule['module']),rule['symbol'])(params=dict(rule['params']))
  expected=bool(upstream.execute_selection(frame.iloc[:history_window(rule)].reset_index(drop=True),'600001','测试股份',sessions[-1]))
  out['matches' if expected==(vendored['status']=='triggered') else 'mismatch']+=1
  if expected!=(vendored['status']=='triggered'):print(rule['id'],expected,vendored['status'])
print(dict(out))
assert not out['mismatch']
