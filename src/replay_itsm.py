"""Reproduz correlação Elastic -> ServiceNow simulado, sem conector externo."""
import argparse,json
from pathlib import Path
from .itsm import MockITSM,build_payload
from .elastic import Client,rows_from
from .canvas import PREFIX

def from_elastic(client,index,fields):
    if client.call('GET','/').get('cluster_name')!='ifmg-reliability-lab':raise RuntimeError('Cluster fora do laboratório')
    sql=f'SELECT {", ".join(fields)} FROM "{PREFIX}{index}"'
    result=client.call('POST','/_sql',{'query':sql,'fetch_size':500})
    columns=[c['name'] for c in result['columns']]
    out=[dict(zip(columns,row)) for row in result['rows']]
    while result.get('cursor'):
        result=client.call('POST','/_sql',{'cursor':result['cursor']})
        out.extend(dict(zip(columns,row)) for row in result.get('rows',[]))
    return out

def replay(alarms,runs,storage):
    lookup={r['run_id']:r for r in runs}; db=MockITSM(str(storage))
    created=0; duplicates=0; resolved=0; blocked=0
    for a in alarms:
        payload=build_payload(a,a['signal'],a['severity'])
        if payload['correlation_id']!=a['alert_id']:raise ValueError('Identificador de correlação inválido')
        _,new=db.upsert(payload);created+=int(new);duplicates+=int(not new)
        if a['state']=='RECUPERADO':
            r=lookup.get(a['run_id'])
            if r and r['final_status']=='SUCCESS' and r['validation_pass']==1:
                previous=next(x for x in db.rows() if x['correlation_id']==a['alert_id'])
                if previous['status']!='RESOLVED':
                    db.resolve(a['alert_id'],f"SUCCESS e validação aprovada: {a['run_id']}")
                    resolved+=1
            else:blocked+=1
    all_rows=db.rows()
    result={'recebidos':len(alarms),'criados':created,'repeticoes':duplicates,'novas_resolucoes':resolved,'resolucoes_bloqueadas':blocked,'incidentes_persistidos':len(all_rows)}
    db.close();return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',choices=['arquivo','elastic'],default='arquivo');p.add_argument('--db',type=Path,default=Path('generated/itsm.sqlite'));a=p.parse_args()
    a.db.parent.mkdir(parents=True,exist_ok=True)
    if a.source=='elastic':
        c=Client();alarms=from_elastic(c,'alarms',['alert_id','run_id','pipeline_id','domain','system','signal','severity','state'])
        runs=from_elastic(c,'runs',['run_id','final_status','validation_pass'])
    else:
        alarms=rows_from(Path('generated/alarms.jsonl'));runs=rows_from(Path('generated/runs.jsonl'))
    print(json.dumps(replay(alarms,runs,a.db),ensure_ascii=False,indent=2))
