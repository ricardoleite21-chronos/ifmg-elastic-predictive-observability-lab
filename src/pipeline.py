"""Reproducible synthetic portfolio lab; no production connectivity."""
from __future__ import annotations
import argparse, json, math, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.cluster import KMeans, DBSCAN, AgglomerativeClustering
from sklearn.decomposition import PCA
from sklearn.impute import SimpleImputer
from sklearn.metrics import (accuracy_score, precision_score, recall_score, f1_score, roc_auc_score,
                             average_precision_score, brier_score_loss, confusion_matrix, silhouette_score)
from sklearn.neighbors import KNeighborsClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
import joblib

FEATURES = ['queue_min','upstream_lag_min','input_ratio','cpu_pressure_pct','dependency_failures',
            'prior_failure_rate','prior_p95_min','sla_min','source_freshness_min','planned_rows_log']
OUTCOMES = ['initial_fail','sla_miss']
SYSTEMS = ('Bronze','Silver','Gold','Dashboard Databricks')
OBSERVED = ('SUCCESS','FAILED')
DOMAINS = ('Captação','Acadêmico','Financeiro','Permanência','Marketing','Aprendizagem')
SEED=42
INDEX_PREFIX='ifmg-reliability'
def sigmoid(x): return 1/(1+math.exp(-x))
def iso(ts): return pd.Timestamp(ts).isoformat().replace('+00:00','Z')
def safe_num(v): return None if pd.isna(v) else v.item() if isinstance(v,np.generic) else v
def records(df):
    return [{k:safe_num(v) for k,v in row.items()} for row in df.to_dict(orient='records')]
def generate(as_of='2026-12-30', days=90, seed=SEED):
    """One logical delivery per pipeline/day; separate unresolved future forecast.
    Pipeline metadata and all events are fictional.
    """
    if days<45: raise ValueError('At least 45 days required for temporal split')
    rng=np.random.default_rng(seed); anchor=pd.Timestamp(as_of,tz='UTC').normalize()
    domains=[(f'P{di+1:02d}-{n+1:02d}',d) for di,d in enumerate(DOMAINS) for n in range(4)]
    catalog=[]
    for group,domain in domains:
        for k,system in enumerate(SYSTEMS):
            catalog.append(dict(pipeline_id=f'{group}-{k+1}',domain=domain,system=system,
              chain_id=group,stage=k+1,upstream_id=f'{group}-{k}' if k else 'SOURCE',
              criticality='Alta' if group.endswith(('01','02')) else 'Padrão',
              baseline=round(float(rng.uniform(15,42)+k*10),2),
              planned_rows=int(rng.integers(1000,850000))))
    histories={j['pipeline_id']:[] for j in catalog}; completed=[]; upcoming=[]
    for i in range(days+1):
        day=anchor-pd.Timedelta(days=days-i)
        prior_by_chain={}
        future=i==days
        for j in catalog:
            pid=j['pipeline_id']; system=j['system']; stage=j['stage']; hist=histories[pid]
            # Prior records only; no eventual outcome of the target run as feature.
            recent=hist[-14:]
            prior_rate=sum(x['initial_fail'] for x in recent)/len(recent) if recent else .08
            prior_p95=float(np.percentile([x['duration_min'] for x in recent],95)) if recent else j['baseline']*1.3
            prev=prior_by_chain.get(j['chain_id'])
            scheduled=day+pd.Timedelta(hours=stage*2,minutes=int(j['chain_id'][-2:])*5)
            observed=scheduled-pd.Timedelta(minutes=15)
            shock=rng.random()<.11
            # For tomorrow's forecast the preceding stage is NOT assumed complete.
            upstream_known=bool(prev and not future and prev['final_status'] in OBSERVED and pd.Timestamp(prev['completed_at'])<=observed)
            dep=int(prev['initial_fail'] if upstream_known else (rng.random()<prior_rate*.55))
            lag=max(0,float(rng.gamma(2.0,3.0)+dep*16+(rng.uniform(18,47) if shock else 0)))
            queue=max(0,float(rng.gamma(2,2.5)+(10 if shock else 0)+rng.normal(0,1)))
            ratio=max(.08,float(rng.lognormal(0,.33)+(1.3 if shock else 0)))
            pressure=float(np.clip(rng.normal(48+queue*.9+ratio*5,12),5,100))
            sla=round(j['baseline']*2.0+16,2)
            freshness=float(max(0,rng.normal(8+lag*.6,4)))
            row={k:v for k,v in j.items() if k not in ('baseline','planned_rows')}
            row.update(run_id=f'{day.date()}-{pid}',date=str(day.date()),scheduled_at=iso(scheduled),
              observation_at=iso(observed),upstream_signal='Terminal observado' if upstream_known else 'Estimativa pré-execução simulada',queue_min=round(queue,2),
              upstream_lag_min=round(lag,2),input_ratio=round(ratio,4),cpu_pressure_pct=round(pressure,2),
              dependency_failures=dep,prior_failure_rate=round(prior_rate,4),prior_p95_min=round(prior_p95,2),
              sla_min=sla,source_freshness_min=round(freshness,2),planned_rows_log=round(math.log1p(j['planned_rows']),4))
            if future:
                upcoming.append(row)
                continue
            failprob=sigmoid(-3.7+queue*.045+lag*.044+dep*.55+ratio*.47+pressure*.013+prior_rate*1.1)
            fail=int(rng.random()<failprob)
            excluded=rng.random(); cancelled=excluded<.012; skipped=.012<=excluded<.018; missing=.018<=excluded<.027
            cause='none'
            if fail:
                cause=(rng.choice(['source_timeout','credential_expiry','compute_pressure','data_contract','dependency','permission'],p=[.24,.09,.24,.19,.15,.09])).item()
            eligible=bool(fail and cause in ('source_timeout','compute_pressure') and dep==0)
            attempted=int(eligible and not (cancelled or skipped or missing) and rng.random()<.74)
            recovered=int(attempted and rng.random()<.72)
            duration=max(2.0,j['baseline']*ratio*.75+queue+lag*.4+rng.normal(0,8)+(attempted*18))
            final_status='CANCELLED' if cancelled else 'SKIPPED_CONCURRENCY' if skipped else 'MISSING_TERMINAL' if missing else 'SUCCESS' if not fail or recovered else 'FAILED'
            valid=int(final_status=='SUCCESS' and rng.random()> (.025 if stage in (2,3) else .008))
            availability=int(valid and stage==4)
            # Delivery failure is a missed SLA; cancellations are excluded.
            miss=int(not valid or duration>sla) if final_status in OBSERVED else 0
            row.update(completed_at=None if missing else iso(scheduled+pd.Timedelta(minutes=duration)),event_at=iso(scheduled+pd.Timedelta(minutes=sla if missing else duration)),initial_fail=fail if final_status in OBSERVED else 0,sla_miss=miss,final_status=final_status,validation_pass=valid,dashboard_available=availability,
                       duration_min=None if missing else round(duration,2),success_flag=int(final_status=='SUCCESS'),delivery_valid=valid,
                       failure_flag=int(final_status=='FAILED'),cancel_flag=int(cancelled),skip_flag=int(skipped),missing_flag=int(missing),
                       retry_attempted=attempted,retry_recovered=recovered,error_family=cause if final_status in OBSERVED else final_status.lower(),
                       repair_candidate=int(eligible and final_status in OBSERVED),criticality_weight=2 if j['criticality']=='Alta' else 1)
            completed.append(row); prior_by_chain[j['chain_id']]=row
            if final_status in OBSERVED: hist.append(row)
    raw=pd.DataFrame(completed); upcoming=pd.DataFrame(upcoming)
    # Deliberate data quality defects: duplicates + numeric missing/invalid + one missing key.
    raw=pd.concat([raw,raw.iloc[:12].copy()],ignore_index=True)
    bad=raw.iloc[15].copy(); bad['run_id']=None; raw=pd.concat([raw,pd.DataFrame([bad])],ignore_index=True)
    raw.loc[raw.index[50:70],'cpu_pressure_pct']=np.nan
    raw.loc[raw.index[100:110],'queue_min']=-99
    return raw,upcoming,pd.DataFrame(catalog)

def clean(raw):
    missing=int(raw.run_id.isna().sum())
    df=raw.dropna(subset=['run_id']).copy()
    duplicates=int(df.duplicated('run_id').sum()); df=df.drop_duplicates('run_id').copy()
    invalid=(df.queue_min<0)|(df.cpu_pressure_pct<0)|(df.cpu_pressure_pct>100)
    invalid_count=int(invalid.sum()); df.loc[df.queue_min<0,'queue_min']=np.nan
    df.loc[(df.cpu_pressure_pct<0)|(df.cpu_pressure_pct>100),'cpu_pressure_pct']=np.nan
    nulls=int(df[FEATURES].isna().sum().sum())
    df=df.sort_values(['date','pipeline_id']).reset_index(drop=True)
    checks=[
       {'check_name':'Linhas brutas','count':len(raw),'status':'INFO'},
       {'check_name':'Chave ausente (quarentena)','count':missing,'status':'TRATADO'},
       {'check_name':'IDs duplicados (removidos)','count':duplicates,'status':'TRATADO'},
       {'check_name':'Registros numéricos inválidos','count':invalid_count,'status':'TRATADO'},
       {'check_name':'Células nulas (imputação no treino)','count':nulls,'status':'MITIGADO'},
       {'check_name':'Execuções curadas','count':len(df),'status':'INFO'},
       {'check_name':'IDs únicos','count':df.run_id.nunique(),'status':'APROVADO'},
    ]
    assert len(raw)==len(df)+missing+duplicates
    return df,pd.DataFrame(checks)

def split(df):
    usable=df.loc[df.final_status.isin(OBSERVED)].copy()
    dates=sorted(usable.date.unique()); n=len(dates); a=dates[int(n*.65)]; b=dates[int(n*.82)]
    return usable[usable.date<a],usable[(usable.date>=a)&(usable.date<b)],usable[usable.date>=b]

def measure(y,p,threshold):
    label=(p>=threshold).astype(int); tn,fp,fn,tp=confusion_matrix(y,label,labels=[0,1]).ravel()
    return dict(accuracy=accuracy_score(y,label),precision=precision_score(y,label,zero_division=0),
      recall=recall_score(y,label,zero_division=0),f1=f1_score(y,label,zero_division=0),
      roc_auc=roc_auc_score(y,p),average_precision=average_precision_score(y,p),brier=brier_score_loss(y,p),
      tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),support=len(y))
def classify(df, forecast):
    tr,va,te=split(df); metrics=[]; confusion=[]; thresholds=[]; pred=forecast.copy(); models={}
    for target in OUTCOMES:
        candidates={'Decision Tree':make_pipeline(SimpleImputer(strategy='median'),DecisionTreeClassifier(max_depth=5,min_samples_leaf=35,random_state=SEED)),
                    'KNN':make_pipeline(SimpleImputer(strategy='median'),StandardScaler(),KNeighborsClassifier(n_neighbors=45,weights='distance'))}
        selected=[]
        for name,pipe in candidates.items():
            pipe.fit(tr[FEATURES],tr[target]); pv=pipe.predict_proba(va[FEATURES])[:,1]
            choices=[(f1_score(va[target],pv>=th,zero_division=0),-abs(th-.5),th) for th in np.arange(.1,.81,.05)]
            f,_,threshold=max(choices)
            selected.append((f,name,float(threshold),pipe))
        best=max(selected,key=lambda x:(x[0],x[1]))
        for f,name,threshold,pipe in selected:
            p=pipe.predict_proba(te[FEATURES])[:,1]; m=measure(te[target],p,threshold)
            metrics.append({'target':target,'target_label':'Falha inicial' if target=='initial_fail' else 'Violação de SLA','model':name,'threshold':threshold,'selected':int(name==best[1]),'validation_f1':f,**m})
            for cell in ('tn','fp','fn','tp'):
                confusion.append({'target':target,'target_label':'Falha inicial' if target=='initial_fail' else 'Violação de SLA','model':name,'cell':cell.upper(),'count':m[cell],'selected':int(name==best[1])})
        _,name,threshold,pipe=best
        prob=pipe.predict_proba(pred[FEATURES])[:,1]
        pred[target+'_risk']=prob.round(4); pred[target+'_flag']=(prob>=threshold).astype(int)
        pred[target+'_model']=name; pred[target+'_threshold']=round(threshold,4)
        models[target]=pipe
        thresholds.append({'target':target,'model':name,'threshold':threshold,'train_rows':len(tr),'validation_rows':len(va),'test_rows':len(te),
                 'train_end':tr.date.max(),'validation_start':va.date.min(),'validation_end':va.date.max(),'test_start':te.date.min(),'test_end':te.date.max()})
    pred['risk_band']=np.where((pred.initial_fail_flag==1)&(pred.sla_miss_flag==1),'Falha e SLA',
        np.where(pred.sla_miss_flag==1,'Risco SLA',np.where(pred.initial_fail_flag==1,'Risco falha','Abaixo do limiar')))
    pred['review_priority']=np.maximum(pred.initial_fail_risk,pred.sla_miss_risk)*np.where(pred.criticality=='Alta',1.2,1)
    pred['review_priority']=pred.review_priority.round(4); pred['action']='Revisar sinais prévios; sem reparo automático'
    return pred,pd.DataFrame(metrics),pd.DataFrame(confusion),pd.DataFrame(thresholds),models

def profile(df):
    e=df[df.final_status.isin(OBSERVED)].copy()
    g=e.groupby(['pipeline_id','system','domain','chain_id','stage','upstream_id','criticality']).agg(
      mean_duration=('duration_min','mean'),p95_duration=('duration_min',lambda v:np.quantile(v,.95)),
      failure_rate=('initial_fail','mean'),sla_breach_rate=('sla_miss','mean'),
      mean_queue=('queue_min','mean'),mean_upstream_lag=('upstream_lag_min','mean'),
      mean_input_ratio=('input_ratio','mean'),recovered=('retry_recovered','sum'),runs=('run_id','count')).reset_index()
    cols=['mean_duration','p95_duration','failure_rate','sla_breach_rate','mean_queue','mean_upstream_lag','mean_input_ratio']
    z=StandardScaler().fit_transform(g[cols]); projection=PCA(n_components=2,random_state=SEED).fit(z)
    pc=projection.transform(z); g['pc1']=pc[:,0]; g['pc2']=pc[:,1]
    k=KMeans(n_clusters=4,n_init=20,random_state=SEED).fit_predict(z)
    db=DBSCAN(eps=1.15,min_samples=4).fit_predict(z)
    h=AgglomerativeClustering(n_clusters=4).fit_predict(z)
    g['kmeans_cluster']=[f'K{v}' for v in k]; g['dbscan_cluster']=['Noise' if v==-1 else f'D{v}' for v in db]; g['hier_cluster']=[f'H{v}' for v in h]
    stats=[]
    for name,lbl in [('K-Means',k),('DBSCAN',db),('Hierarchical',h)]:
        valid=lbl!=-1; distinct=len(set(lbl[valid])); score=float(silhouette_score(z[valid],lbl[valid])) if 2<=distinct<sum(valid) else None
        stats.append({'algorithm':name,'clusters':distinct,'noise':int(sum(~valid)),'silhouette':score,'samples':len(g),'pca_variance':float(projection.explained_variance_ratio_.sum())})
    return g,pd.DataFrame(stats)

def build_funnel(curated):
    """Coorte aninhada identificada por data e cadeia, sem bypass de predecessores."""
    rows=[]
    for scope,g in [('Todos os produtos',curated),*list(curated.groupby('domain'))]:
        status=g.pivot(index=['date','chain_id'],columns='stage',values='delivery_valid')
        miss=g.pivot(index=['date','chain_id'],columns='stage',values='sla_miss')
        assert status.notna().all().all() and list(status.columns)==[1,2,3,4]
        masks=[np.ones(len(status),dtype=bool)]
        for i in (1,2,3,4): masks.append(masks[-1] & (status[i].to_numpy()==1))
        masks.append(masks[-1] & (miss.to_numpy()==0).all(axis=1))
        labels=['01 Cadeias programadas','02 Bronze validada','03 Silver validada','04 Gold validada','05 Dashboard disponível','06 Dentro do SLA']
        previous=len(status)
        for order,(label,mask) in enumerate(zip(labels,masks),1):
            n=int(np.sum(mask)); rows.append(dict(scope=scope,stage_order=order,stage_label=label,chains=n,loss=previous-n,
               conversion_pct=round(100*n/len(status),2),step_pct=round(100*n/previous,2) if previous else 0))
            previous=n
    return pd.DataFrame(rows)

def chain_delivery(curated):
    rows=[]
    for (day,cid),g in curated.groupby(['date','chain_id']):
        g=g.sort_values('stage'); assert list(g.stage)==[1,2,3,4]
        flags=list(g.delivery_valid.astype(int)); statuses=list(g.final_status)
        valid_stages=list(np.cumprod(flags))
        first=next((i for i,v in enumerate(flags) if not v),None)
        first_blocker='Nenhuma' if first is None else str(g.iloc[first].system)
        failure_reason='Sem bloqueio' if first is None else (statuses[first] if statuses[first]!='SUCCESS' else 'QUALIDADE')
        all_sla=int(all(flags) and not g.sla_miss.any())
        rows.append({'date':day,'chain_id':cid,'domain':g.iloc[0].domain,'criticality':g.iloc[0].criticality,
            'bronze_valid':int(valid_stages[0]),'silver_valid':int(valid_stages[1]),'gold_valid':int(valid_stages[2]),
            'dashboard_valid':int(valid_stages[3]),'sla_valid':all_sla,'first_blocker':first_blocker,'blocking_reason':failure_reason,
            'downstream_independent_success':int(first is not None and any(flags[first+1:]))})
    return pd.DataFrame(rows)

def alarmism(pred,curated,as_of):
    from .itsm import MockITSM,build_payload
    clock=iso(pd.Timestamp(as_of,tz='UTC')); events=[]; alarms=[]; ticket_meta={}; itsm=MockITSM()
    def emit(r,signal,severity,historical=False,recovered=False):
        payload=build_payload(r,signal,severity)
        num,created=itsm.upsert(payload)
        alert_at=r['event_at'] if historical else clock
        event={'event_id':f'E{len(events)+1:06d}','alert_id':payload['correlation_id'],'signal':signal,
               'run_id':r['run_id'],'system':r['system'],'event_at':alert_at,'valid':1,'duplicate':int(not created),'disposition':'CORRELACIONADO'}
        events.append(event)
        # Alarm and incident unique by correlation. A repeated alert cannot reopen a resolved ticket.
        if not created: return
        if recovered:
            itsm.resolve(payload['correlation_id'],f'Execução {r["run_id"]}: SUCCESS e validação da entrega aprovada (simulação)')
        alarm={'alert_id':payload['correlation_id'],'alert_at':alert_at,'severity':severity,'signal':signal,'system':r['system'],
               'pipeline_id':r['pipeline_id'],'run_id':r['run_id'],'domain':r['domain'],'risk_band':r.get('risk_band','Retrospectivo'),
               'sla_risk':r.get('sla_miss_risk'),'failure_risk':r.get('initial_fail_risk'),
               'state':'RECUPERADO' if recovered else 'ATIVO','incident_number':num,
               'diagnosed':int(historical),'evidence':r.get('error_family','Sinais de risco; diagnóstico pendente')}
        alarms.append(alarm);ticket_meta[payload['correlation_id']]=alarm
    for r in records(pred):
        flags=[]
        if r['initial_fail_flag'] or r['sla_miss_flag']: flags.append('RISCO_PREDITIVO')
        if r['dependency_failures']>0: flags.append('DEPENDENCIA')
        for signal in flags:
            severity='ALTA' if r['criticality']=='Alta' and (r['sla_miss_flag'] or signal=='DEPENDENCIA') else 'MEDIA'
            emit(r,signal,severity);emit(r,signal,severity)
    for r in records(curated):
        status=r['final_status']; severity='ALTA' if r['criticality']=='Alta' else 'MEDIA'
        if status in ('CANCELLED','SKIPPED_CONCURRENCY'):
            events.append({'event_id':f'E{len(events)+1:06d}','alert_id':'','signal':status,'run_id':r['run_id'],
                           'system':r['system'],'event_at':r['event_at'],'valid':0,'duplicate':0,'disposition':'DESCARTADO'})
            continue
        if status=='MISSING_TERMINAL':
            emit(r,'AUSENCIA_ATUALIZACAO' if r['system'] in ('Gold','Dashboard Databricks') else 'SEM_TERMINAL',severity,True)
            continue
        if r['initial_fail']==1:
            emit(r,'FALHA_EXECUCAO',severity,True,r['delivery_valid']==1)
        if r['sla_miss']==1 and r['duration_min']>r['sla_min']:
            emit(r,'ATRASO_SLA',severity,True,r['delivery_valid']==1)
        if status=='SUCCESS' and r['validation_pass']==0:
            emit(r,'QUALIDADE',severity,True,False)
    tickets=[]
    for t in itsm.rows():
        r=ticket_meta[t['correlation_id']]
        tickets.append({**t,'system':r['system'],'domain':r['domain'],'signal':r['signal'],'severity':r['severity'],'pipeline_id':r['pipeline_id'],'diagnosed':r['diagnosed']})
    itsm.close()
    ev=pd.DataFrame(events); al=pd.DataFrame(alarms); ti=pd.DataFrame(tickets)
    counts=[len(ev),int(ev.valid.sum()),len(al),int(al.diagnosed.sum()),int((al.state=='RECUPERADO').sum())]
    labels=['01 Eventos avaliados','02 Alertas válidos','03 Incidentes correlacionados','04 Diagnósticos com evidência','05 Recuperações validadas']
    rows=[]
    for i,(label,n) in enumerate(zip(labels,counts),1):
        prev=counts[i-2] if i>1 else n
        rows.append({'stage_order':i,'stage_label':label,'chains':n,'loss':prev-n,'conversion_pct':round(100*n/counts[0],2),
                     'step_pct':round(100*n/prev,2) if prev else 0})
    return al,ti,ev,pd.DataFrame(rows)

def run(as_of='2026-12-30',days=90,seed=SEED):
    raw,forecast,catalog=generate(as_of,days,seed); curated,quality=clean(raw)
    pred,metrics,conf,thresholds,models=classify(curated,forecast)
    profiles,cluster_metrics=profile(curated)
    eligible=curated[curated.final_status.isin(OBSERVED)].copy()
    eligible['delivered_on_time']=((eligible.delivery_valid==1)&(eligible.sla_miss==0)).astype(int)
    daily=eligible.groupby('date').agg(runs=('run_id','count'),successes=('success_flag','sum'),initial_failures=('initial_fail','sum'),final_failures=('failure_flag','sum'),sla_misses=('sla_miss','sum'),recovered=('retry_recovered','sum'),on_time=('delivered_on_time','sum')).reset_index()
    daily['success_rate']=daily.successes/daily.runs; daily['sla_attainment']=daily.on_time/daily.runs
    # Last 7 completed days and previous 7, anchored to synthetic scenario.
    ds=sorted(daily.date.unique()); eligible['period']=np.select([eligible.date>=ds[-7],eligible.date>=ds[-14]],['Atual 7d','Anterior 7d'],default='Histórico')
    periods=eligible.groupby(['period','system','domain']).agg(runs=('run_id','count'),successes=('success_flag','sum'),sla_misses=('sla_miss','sum'),final_failures=('failure_flag','sum')).reset_index()
    # eligible rows only; explicit no causal attribution from a correlation.
    incidents=eligible[eligible.initial_fail==1].copy()
    incidents['review_status']=np.where(incidents.repair_candidate==1,'Candidato: verificar política e dependências','Escalar ao responsável; sem retry cego')
    chains=chain_delivery(curated); funnel=build_funnel(curated); alarms,tickets,events,alert_funnel=alarmism(pred,curated,as_of)
    from .funnel_visual import build_visual
    visual=build_visual(funnel,alert_funnel)
    data={'funnel-visual':visual,'chains':chains,'raw':raw,'alert-funnel':alert_funnel,'events':events,'funnel':funnel,'alarms':alarms,'tickets':tickets,'runs':curated,'daily':daily,'periods':periods,'forecast':pred,'metrics':metrics,'confusion':conf,
          'thresholds':thresholds,'profiles':profiles,'cluster-metrics':cluster_metrics,'quality':quality,'incidents':incidents,'catalog':catalog}
    summary={'scenario_as_of':as_of,'seed':seed,'days':days,'raw_rows':len(raw),'curated_rows':len(curated),'eligible_runs':len(eligible),
      'cancelled':int(curated.cancel_flag.sum()),'skipped':int(curated.skip_flag.sum()),'missing_terminal':int(curated.missing_flag.sum()),'validated_deliveries':int(curated.delivery_valid.sum()),'initial_failures':int(eligible.initial_fail.sum()),'final_failures':int(eligible.failure_flag.sum()),
      'success_rate':float(eligible.success_flag.mean()),'sla_attainment':float(eligible.delivered_on_time.mean()),
      'retries':int(eligible.retry_attempted.sum()),'recovered':int(eligible.retry_recovered.sum()),
      'forecast_count':len(pred),'flagged_forecast':int((pred.risk_band!='Abaixo do limiar').sum()),'pipeline_count':len(profiles),
      'selected_models':records(metrics[metrics.selected==1]),'split':records(thresholds),'clustering':records(cluster_metrics),
      'quality':records(quality),'funnel':records(funnel[funnel.scope=='Todos os produtos']),
      'alert_funnel':records(alert_funnel),'alert_count':len(alarms),'ticket_count':len(tickets),'duplicates_suppressed':int(tickets.repeats.sum()),'resolved_simulated':int((tickets.status=='RESOLVED').sum())}
    return data,summary,models

def write(out, data, summary, models):
    out.mkdir(parents=True,exist_ok=True)
    for name,df in data.items():
        rows=records(df)
        (out/(name+'.jsonl')).write_text(''.join(json.dumps(r,allow_nan=False,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False),encoding='utf-8')
    for name,model in models.items(): joblib.dump(model,out/(name+'.joblib'))
    # manifest of data products, not serialised estimators
    (out/'manifest.json').write_text(json.dumps({p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob('*.jsonl'))},indent=2))
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--as-of',default='2026-12-30');ap.add_argument('--days',type=int,default=90);ap.add_argument('--seed',type=int,default=42);ap.add_argument('--output',type=Path,default=Path('generated'))
    args=ap.parse_args(); d,s,m=run(args.as_of,args.days,args.seed);write(args.output,d,s,m);print(json.dumps(s,indent=2))
