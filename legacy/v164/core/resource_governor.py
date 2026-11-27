"""Host thermal/resource governor with conservative low-power transitions."""
from __future__ import annotations
import json, os, time
from pathlib import Path
from typing import Any
ROOT=Path(__file__).resolve().parent.parent
SKILLS=ROOT/"memory"/"skills"
STATE=ROOT/"memory"/"rafael_engine_v2"/"resource_governor.json"

def _read(p:Path, default):
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return default

def _write(p:Path,d):
    p.parent.mkdir(parents=True,exist_ok=True); t=p.with_suffix('.tmp'); t.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8'); os.replace(t,p)

def sample(threshold_c:float=85.0, *, memory_percent:float|None=None, cpu_percent:float|None=None)->dict[str,Any]:
    hottest=None; temps={}
    try:
        import psutil
        for name, entries in (psutil.sensors_temperatures() or {}).items():
            for e in entries:
                cur=getattr(e,'current',None)
                if cur is not None: temps[f"{name}:{getattr(e,'label','')}".strip(':')]=float(cur)
        hottest=max(temps.values()) if temps else None
        cpu=float(psutil.cpu_percent(interval=None)) if cpu_percent is None else float(cpu_percent)
        mem=float(psutil.virtual_memory().percent) if memory_percent is None else float(memory_percent)
    except Exception:
        cpu=50.0 if cpu_percent is None else float(cpu_percent); mem=50.0 if memory_percent is None else float(memory_percent)
    critical=bool((hottest is not None and hottest>=threshold_c) or cpu>=95.0 or mem>=92.0)
    return {'ok':True,'critical':critical,'hottest_c':hottest,'temperatures_c':temps,'cpu_percent':round(cpu,1),'memory_percent':round(mem,1),'threshold_c':threshold_c}

def enter_low_power(reason:str, *, player:Any=None)->dict[str,Any]:
    result={'ok':True,'changed':False,'reason':reason}
    try:
        from actions.background_mode import set_background
        result.update(set_background(player, True))
    except Exception as exc: result={'ok':False,'changed':False,'reason':f'background_mode: {exc}'}
    # Disable non-essential cron by flag, without destroying schedules.
    cron=SKILLS/'background_cron_engine.json'; data=_read(cron,{})
    if data.get('enabled',True):
        data['runtime_paused']=True; data['pause_reason']=reason; data['paused_at']=time.time(); _write(cron,data)
    state=_read(STATE,{})
    state.update({'low_power':True,'reason':reason,'updated_at':time.time(),'cron_paused':True,'llm_context_profile':'compact'})
    _write(STATE,state)
    return {'ok':bool(result.get('ok',True)),'low_power':True,'cron_paused':True,'llm_context_profile':'compact','details':result}
