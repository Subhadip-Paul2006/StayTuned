"""Deterministic Phase26/27 checkpoints, artifact identity and local gate checks."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'docs/loop-engineering'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    result={}
    for label,args in [('compile',['-m','compileall','-q','app','tests','scripts']),
                       ('infrastructure',['scripts/validate_agent_infra.py']),
                       ('dependencies',['-m','pip','check'])]:
        p=subprocess.run([sys.executable,*args],cwd=ROOT,capture_output=True,text=True,timeout=45)
        result[label]={'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
        assert p.returncode==0,label
    p=subprocess.run(['git','diff','--check'],cwd=ROOT,capture_output=True,text=True,timeout=15)
    result['diff_check']={'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
    assert p.returncode==0
    log=(BASE/'phase-27-evidence/final-regression.txt').read_text(encoding='utf-8')
    unit=re.search(r'=+\s+(\d+) passed, (\d+) skipped',log)
    integration=re.findall(r'=+\s+(\d+) passed in',log)
    assert unit and integration and '=== integration: exit 0' in log and '=== unit: exit 0' in log
    assert not any(term in log for term in ('Unclosed client','Unclosed connector','Task was destroyed','never retrieved','TIMEOUT after'))
    counts={'unit_passed':int(unit[1]),'unit_skipped':int(unit[2]),'integration_passed':int(integration[-1]),'failed':0}
    result['regression']=counts
    digest=hashlib.sha256(b''.join(str(p.relative_to(ROOT)).encode()+b'\0'+p.read_bytes()
        for p in sorted((ROOT/'app').rglob('*')) if p.suffix in ('.py','.yaml'))).hexdigest()
    for name in ('network-benchmark-final.json','network-benchmark-repeat.json','reuse-provider.json'):
        data=read(BASE/'phase-26-evidence'/name)
        assert data['implementation_sha256']==digest,name
    assert all(read(BASE/'phase-26-evidence/reproducibility.json').values())
    historical=read(BASE/'phase-26-evidence/historical-artifact-hashes.json')
    assert all(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected for name,expected in historical.items())
    result['historical_artifacts_unchanged']=len(historical)
    result['application_sha256']=digest
    for phase in (26,27):
        state=read(BASE/f'PHASE-{phase}-EXECUTION-STATE.json')
        assert state['status']=='PARTIAL' and state['release_recommendation']=='NO-GO'
        assert state['verification']==counts
    roadmap=read(ROOT/'.loop-engineering-state.json')
    assert roadmap['metrics']['total_tests_passed']==counts['unit_passed']+counts['integration_passed']
    assert roadmap['metrics']['total_tests_skipped']==counts['unit_skipped']
    reports=[BASE/f'PHASE-{phase}-EXECUTION-REPORT.md' for phase in (26,27)]
    reports += [ROOT/'docs/engineering/operations.md',BASE/'PHASE-27-SOURCE-COMPATIBILITY.md']
    for report in reports:
        text=report.read_text(encoding='utf-8')
        assert '<!-- FINAL_' not in text
        assert '\u00e2\u20ac' not in text
        for target in re.findall(r'\]\(([^)]+)\)',text):
            if target.startswith(('https://','http://')):continue
            path=(report.parent/target.split('#')[0]).resolve()
            if path==BASE/'phase-27-evidence/validation.json':continue
            assert path.is_file(),f'Broken local link in {report.name}'
    # Never emit secret values. Only check sufficiently long configured tokens.
    from dotenv import dotenv_values
    secrets=[str(v) for k,v in dotenv_values(ROOT/'.env').items() if v and len(str(v))>=12 and ('TOKEN' in k or 'API_KEY' in k)]
    evidence=[p for phase in (26,27) for p in (BASE/f'phase-{phase}-evidence').glob('*') if p.is_file()]
    for path in reports+evidence:
        text=path.read_text(encoding='utf-8')
        assert not any(secret in text for secret in secrets),'Configured secret detected in evidence'
    result['configured_secret_scan']='PASS; values never emitted'
    before=read(BASE/'phase-26-evidence/starting-file-hashes.json')
    current={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ('app','tests','scripts') for p in (ROOT/folder).rglob('*') if p.is_file() and
        (p.suffix=='.py' or p==ROOT/'tests/fixtures/phase26_accuracy.json')}
    result['task_source_manifest']={name:value for name,value in current.items() if before.get(name)!=value}
    result['local_links_states_and_counters']='PASS'
    output=BASE/'phase-27-evidence/validation.json'
    output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('Release evidence validated; offline gates pass, release NO-GO')


if __name__=='__main__':
    main()
