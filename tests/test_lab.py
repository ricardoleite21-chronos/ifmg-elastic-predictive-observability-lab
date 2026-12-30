"""Validação local: lógica, contratos, consultas e artefatos. Não emula motores remotos."""
import ast,hashlib,json,re,sqlite3,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import pandas as pd,numpy as np,yaml
from src.pipeline import FEATURES,OUTCOMES,OBSERVED,run,split,records,build_funnel,clean,generate
from src.itsm import MockITSM,correlation,build_payload
from src.canvas import build as canvas_build,Q,PREFIX,W,H
from src.databricks_assets import build as dashboard_build,TABLES
from src.elastic import mapping,bulk_body,check_url,verify_manifest,load
from src.rules import build as rule_build,RULES

ROOT=Path(__file__).resolve().parents[1]
class Shared(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not hasattr(Shared,'data'):
            Shared.data,Shared.summary,Shared.models=run()
            Shared.db=sqlite3.connect(':memory:')
            for name,df in Shared.data.items():df.to_sql(PREFIX+name,Shared.db,index=False)
            Shared.data['runs'].to_sql('silver_runs',Shared.db,index=False)
            for name in ['gold_chains','gold_daily','gold_funnel','gold_products','gold_weekly']:
                query=(ROOT/'databricks/sql'/f'{name}.sql').read_text()
                pd.read_sql_query(query,Shared.db).to_sql(name,Shared.db,index=False)
            for name in ['forecast','metrics','confusion','thresholds','profiles','cluster-metrics','quality','alarms','tickets','events','alert-funnel','catalog']:
                Shared.data[name].to_sql('gold_'+name.replace('-','_'),Shared.db,index=False)
        cls.data,cls.summary,cls.models,cls.db=Shared.data,Shared.summary,Shared.models,Shared.db
class DataTests(Shared):
    def test_01_dimensions(self):
        self.assertEqual(self.summary['pipeline_count'],96);self.assertEqual(self.summary['curated_rows'],8640)
        self.assertEqual(len(self.data['chains']),2160);self.assertEqual(self.data['runs'].date.nunique(),90)
        self.assertEqual(set(self.data['runs'].system),{'Bronze','Silver','Gold','Dashboard Databricks'})
    def test_02_reconciliation(self):
        self.assertEqual(self.summary['raw_rows']-self.summary['curated_rows'],13)
        self.assertEqual(self.data['runs'].run_id.nunique(),len(self.data['runs']))
        self.assertEqual(self.data['raw'].run_id.isna().sum(),1)
    def test_03_invalid_values(self):
        self.assertFalse((self.data['runs'].queue_min<0).any());self.assertFalse((self.data['runs'].cpu_pressure_pct>100).any())
        self.assertEqual(int(self.data['runs'][FEATURES].isna().sum().sum()),30)
    def test_04_status_denominator(self):
        s=self.summary
        self.assertEqual(s['curated_rows'],s['eligible_runs']+s['cancelled']+s['skipped']+s['missing_terminal'])
        self.assertEqual(s['final_failures'],s['initial_failures']-s['recovered'])
        self.assertTrue(self.data['runs'].loc[self.data['runs'].missing_flag==1,'completed_at'].isna().all())
    def test_05_funnel_nested(self):
        for _,g in self.data['funnel'].groupby('scope'):
            g=g.sort_values('stage_order');self.assertTrue((g.chains.diff().dropna()<=0).all())
            self.assertEqual(g.loss.sum(),g.chains.iloc[0]-g.chains.iloc[-1]);self.assertAlmostEqual(g.conversion_pct.iloc[0],100)
    def test_06_product_partition(self):
        f=self.data['funnel'];tot=f[f.scope=='Todos os produtos'].set_index('stage_order')
        group=f[f.scope!='Todos os produtos'].groupby('stage_order').chains.sum()
        self.assertTrue((tot.chains==group).all())
    def test_07_gold_no_bypass(self):
        c=self.data['chains'];self.assertTrue((c.dashboard_valid<=c.gold_valid).all())
        self.assertTrue((c.gold_valid<=c.silver_valid).all());self.assertTrue((c.silver_valid<=c.bronze_valid).all())
        self.assertTrue((c.sla_valid<=c.dashboard_valid).all());self.assertGreater(c.downstream_independent_success.sum(),0)
    def test_08_sla_numerators(self):
        d=self.data['daily']; self.assertEqual(d.runs.sum(),self.summary['eligible_runs'])
        self.assertAlmostEqual(d.successes.sum()/d.runs.sum(),self.summary['success_rate'])
        self.assertAlmostEqual(d.on_time.sum()/d.runs.sum(),self.summary['sla_attainment'])
    def test_09_temporal_split(self):
        a,b,c=split(self.data['runs']);self.assertLess(a.date.max(),b.date.min());self.assertLess(b.date.max(),c.date.min())
        self.assertEqual(len(a)+len(b)+len(c),self.summary['eligible_runs'])
        self.assertFalse(set(a.run_id)&set(c.run_id));self.assertTrue(set(c.final_status)<=set(OBSERVED))
    def test_10_no_target_leakage(self):
        self.assertFalse(set(FEATURES)&set(OUTCOMES+['duration_min','completed_at','error_family','final_status','validation_pass','delivery_valid']))
        self.assertFalse(set(OUTCOMES)&set(self.data['forecast'].columns));self.assertEqual(len(self.data['forecast']),96)
        self.assertGreater(self.data['forecast'].date.min(),self.data['runs'].date.max())
    def test_11_upstream_temporal_order(self):
        r=self.data['runs']; lookup=r.set_index(['date','pipeline_id'])
        observed=r[r.upstream_signal=='Terminal observado']
        for row in observed.itertuples():
            parent=lookup.loc[(row.date,row.upstream_id)]
            self.assertLessEqual(pd.Timestamp(parent.completed_at),pd.Timestamp(row.observation_at))
    def test_12_train_only_imputation(self):
        a,_,_=split(self.data['runs'])
        for pipe in self.models.values():
            np.testing.assert_allclose(pipe.named_steps['simpleimputer'].statistics_,a[FEATURES].median().values)
    def test_13_metrics_valid(self):
        m=self.data['metrics'];self.assertEqual(len(m),4)
        self.assertTrue(((m[['accuracy','precision','recall','f1','roc_auc','brier','average_precision']]>=0)&(m[['accuracy','precision','recall','f1','roc_auc','brier','average_precision']]<=1)).all().all())
        self.assertTrue((m.tn+m.fp+m.fn+m.tp==m.support).all())
        self.assertTrue((m.groupby('target').selected.sum()==1).all())
    def test_14_model_selection(self):
        m=self.data['metrics'];best=m[m.selected==1].set_index('target')
        for target,g in m.groupby('target'):self.assertEqual(best.loc[target,'validation_f1'],g.validation_f1.max())
    def test_15_predictions_bounds(self):
        f=self.data['forecast']
        for target in OUTCOMES:
            self.assertTrue(f[target+'_risk'].between(0,1).all())
            # rounded probabilities can differ by <0.0001 exactly at threshold.
            decisive=(f[target+'_risk']-f[target+'_threshold']).abs()>.00011
            self.assertTrue((f.loc[decisive,target+'_flag']==(f.loc[decisive,target+'_risk']>=f.loc[decisive,target+'_threshold']).astype(int)).all())
    def test_16_clustering(self):
        p=self.data['profiles'];m=self.data['cluster-metrics'];self.assertEqual(p.kmeans_cluster.nunique(),4);self.assertEqual(p.hier_cluster.nunique(),4)
        self.assertEqual(m.samples.tolist(),[96,96,96]);self.assertTrue(np.isfinite(p[['pc1','pc2']]).all().all())
        self.assertEqual(int(m.loc[m.algorithm=='DBSCAN','noise'].iloc[0]),int((p.dbscan_cluster=='Noise').sum()))
    def test_17_alarm_correlation(self):
        a,t,e=self.data['alarms'],self.data['tickets'],self.data['events']
        self.assertEqual(a.alert_id.nunique(),len(a));self.assertEqual(t.correlation_id.nunique(),len(t))
        self.assertEqual(set(a.alert_id),set(t.correlation_id))
        self.assertEqual(int(e.valid.sum())-int(e.duplicate.sum()),len(a))
        self.assertEqual(t.repeats.sum(),e.duplicate.sum())
    def test_18_alarm_funnel(self):
        g=self.data['alert-funnel']; self.assertEqual(g.chains.iloc[0],len(self.data['events']))
        self.assertEqual(g.chains.iloc[2],len(self.data['tickets']));self.assertTrue((g.chains.diff().dropna()<=0).all())
        self.assertEqual(g.chains.iloc[-1],(self.data['tickets'].status=='RESOLVED').sum())
    def test_19_no_false_recovery(self):
        a=self.data['alarms'];r=self.data['runs'].set_index('run_id')
        for alarm in a[a.state=='RECUPERADO'].itertuples():
            row=r.loc[alarm.run_id];self.assertEqual(row.final_status,'SUCCESS');self.assertEqual(row.validation_pass,1)
        self.assertTrue(self.data['tickets'].loc[self.data['tickets'].status=='RESOLVED','closure_evidence'].notna().all())
    def test_20_cancellations_suppressed(self):
        e=self.data['events'];r=self.data['runs'];invalid=e[e.valid==0]
        self.assertEqual(len(invalid),int(r.cancel_flag.sum()+r.skip_flag.sum()))
        self.assertTrue(invalid.signal.isin(['CANCELLED','SKIPPED_CONCURRENCY']).all())
    def test_21_missing_no_terminal(self):
        r=self.data['runs'];a=self.data['alarms'];missing=set(r[r.missing_flag==1].run_id)
        relevant=set(a[a.signal.isin(['SEM_TERMINAL','AUSENCIA_ATUALIZACAO'])].run_id);self.assertEqual(missing,relevant)
    def test_22_itsm_restart_dedup(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'mock.db';i=MockITSM(str(p));payload=build_payload({'run_id':'R1','pipeline_id':'P1','system':'Gold','domain':'Teste'},'FALHA','ALTA')
            no,created=i.upsert(payload);self.assertTrue(created);i.close()
            i=MockITSM(str(p));no2,created=i.upsert(payload);self.assertFalse(created);self.assertEqual(no,no2)
            with self.assertRaises(ValueError):i.resolve(payload['correlation_id'],'')
            i.resolve(payload['correlation_id'],'SUCCESS + validação');i.upsert(payload)
            self.assertEqual(i.rows()[0]['status'],'RESOLVED');self.assertEqual(i.rows()[0]['repeats'],2);i.close()
    def test_23_immutable_snapshot(self):
        m=verify_manifest(ROOT/'generated')
        self.assertEqual(len(m),len(self.data))
        for n,df in self.data.items():self.assertEqual(len((ROOT/'generated'/f'{n}.jsonl').read_text().splitlines()),len(df))
    def test_24_deterministic_seed(self):
        a,b,c=generate();d,e,f=generate()
        pd.testing.assert_frame_equal(a,d);pd.testing.assert_frame_equal(b,e)
    def test_25_elastic_mapping(self):
        for name,df in self.data.items():
            rows=records(df);schema=mapping(rows);self.assertEqual(set(schema['properties']),set(df.columns))
            self.assertEqual(schema['dynamic'],'strict')
        self.assertEqual(mapping(records(self.data['runs']))['properties']['scheduled_at']['type'],'date')
    def test_26_bulk_idempotence(self):
        rows=records(self.data['runs'].head(3));b=bulk_body('test',rows);lines=b.decode().splitlines()
        self.assertEqual(len(lines),6);self.assertEqual(json.loads(lines[0])['index']['_id'],'0')
        self.assertEqual(b,bulk_body('test',rows))
    def test_27_restrict_external_connections(self):
        self.assertEqual(check_url('http://127.0.0.1:9200'),'http://127.0.0.1:9200')
        for url in ['https://cluster.example.com','http://evil.com','http://user:pw@localhost:9200','http://localhost/x']:
            with self.assertRaises(ValueError):check_url(url)
    def test_28_guard_cluster(self):
        class Foreign:
            def call(self,*a,**k):return {'cluster_name':'empresa'}
        with self.assertRaises(RuntimeError):load(Foreign(),ROOT/'generated')
    def test_29_canvas_layout(self):
        p=canvas_build(); self.assertEqual(len(p),9)
        ids=[]
        for page in p:
            for e in page['elements']:
                ids.append(e['id']);pos=e['position']
                self.assertGreaterEqual(pos['left'],0);self.assertGreaterEqual(pos['top'],0);self.assertLessEqual(pos['left']+pos['width'],W);self.assertLessEqual(pos['top']+pos['height'],H)
        self.assertEqual(len(ids),len(set(ids)))
    def test_30_canvas_artifacts(self):
        p=json.loads((ROOT/'kibana/confiabilidade-preditiva.canvas.json').read_text())
        self.assertEqual(len(p['pages']),9)
        for n in ['funil-entregas','funil-alarmistica']:
            f=json.loads((ROOT/f'kibana/{n}.canvas.json').read_text());self.assertEqual(len(f['pages']),1)
        exprs=[e['expression'] for page in p['pages'] for e in page['elements'] if e['expression'].startswith('essql')]
        self.assertEqual(len(exprs),86)
    def test_31_gold_sql_parity(self):
        expected=self.data['funnel'].sort_values(['scope','stage_order']).reset_index(drop=True)
        actual=pd.read_sql_query('SELECT * FROM gold_funnel ORDER BY scope,stage_order',self.db)
        # Different collations may order accents differently: reconcile via key, not order.
        actual=actual.sort_values(['scope','stage_order']).reset_index(drop=True)
        pd.testing.assert_frame_equal(expected[actual.columns],actual,check_dtype=False,atol=.011)
    def test_32_chain_sql_parity(self):
        expected=self.data['chains'].sort_values(['date','chain_id']).reset_index(drop=True)
        actual=pd.read_sql_query('SELECT * FROM gold_chains ORDER BY date,chain_id',self.db)
        cols=[n for n in actual.columns if n in expected.columns];pd.testing.assert_frame_equal(expected[cols],actual[cols],check_dtype=False)
    def test_33_daily_sql_parity(self):
        expected=self.data['daily'].sort_values('date').reset_index(drop=True)
        actual=pd.read_sql_query('SELECT * FROM gold_daily ORDER BY date',self.db)
        pd.testing.assert_frame_equal(expected[actual.columns],actual,check_dtype=False,atol=1e-12)
    def test_34_dashboard_bindings(self):
        d=dashboard_build();data={v['name'] for v in d['datasets']};self.assertEqual(len(d['pages']),3)
        for page in d['pages']:
            occupied=set()
            for item in page['layout']:
                pos=item['position']
                for x in range(pos['x'],pos['x']+pos['width']):
                    for y in range(pos['y'],pos['y']+pos['height']):
                        self.assertLess(x,12);self.assertNotIn((x,y),occupied);occupied.add((x,y))
                w=item['widget']
                if 'spec' not in w:continue
                q=w['queries'][0]['query'];fields={v['name'] for v in q['fields']};self.assertIn(q['datasetName'],data)
                enc=w['spec']['encodings']
                for v in enc.values():
                    for cell in v if isinstance(v,list) else [v]:self.assertIn(cell['fieldName'],fields)
    def test_35_dashboard_catalog_safe(self):
        with self.assertRaises(ValueError):dashboard_build('x; drop')
        d=dashboard_build('lab_demo')
        for ds in d['datasets']:self.assertIn('`lab_demo`.`ifmg_reliability_lab`.',ds['queryLines'][0])
    def test_36_notebooks_compile(self):
        for p in (ROOT/'databricks/notebooks').glob('*.py'):
            ast.parse(p.read_text());self.assertIn('confirmar_sandbox',p.read_text())
        j=yaml.safe_load((ROOT/'resources/lakeflow_job.yml').read_text())
        tasks=j['resources']['jobs']['pipeline_ifmg']['tasks'];self.assertEqual([t['task_key'] for t in tasks],['bronze','silver','gold','validar'])
    def test_37_compose_local(self):
        c=yaml.safe_load((ROOT/'compose.yaml').read_text())
        for name in ['elasticsearch','kibana']:self.assertTrue(all(p.startswith('127.0.0.1:') for p in c['services'][name]['ports']))
        self.assertEqual(c['services']['elasticsearch']['environment']['cluster.name'],'ifmg-reliability-lab')
    def test_38_rules_no_external_action(self):
        rules=rule_build();self.assertEqual(len(rules),7)
        for name,r in rules.items():
            self.assertEqual(r['actions'],[]);self.assertEqual(r['params']['timeField'],'alert_at');self.assertIn('state == "ATIVO"',r['params']['esqlQuery']['esql'])
            signals=RULES[name][1];self.assertGreaterEqual(len(self.data['alarms'][self.data['alarms'].signal.isin(signals)]),1)
    def test_39_input_files_match(self):
        for name in TABLES:
            self.assertEqual((ROOT/'databricks/input'/f'{name}.jsonl').read_bytes(),(ROOT/'generated'/f'{name}.jsonl').read_bytes())
    def test_40_certificate_exists(self):
        p=ROOT/'certificates/IFMG_Big_Data_Copia_Publica.pdf';self.assertGreater(p.stat().st_size,10000)
        self.assertNotIn(b'66e04df2',p.read_bytes())
    def test_41_warnings_historical(self):
        self.assertTrue(self.data['forecast'].action.str.contains('sem reparo').all())
    def test_42_itsm_payload_field(self):
        t=self.data['tickets'].iloc[0];p=json.loads(t.payload)
        self.assertEqual(p['correlation_id'],t.correlation_id);self.assertTrue(p['short_description'].startswith('[LAB]'))
    def test_43_replay_integration(self):
        from src.replay_itsm import replay
        a=records(self.data['alarms'].head(80));r=records(self.data['runs'])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'mock.sqlite';first=replay(a,r,p);second=replay(a,r,p)
            self.assertEqual(first['criados'],len(a));self.assertEqual(second['criados'],0)
            self.assertEqual(second['repeticoes'],len(a));self.assertEqual(second['incidentes_persistidos'],len(a))
    def test_44_replay_requires_evidence(self):
        from src.replay_itsm import replay
        a=records(self.data['alarms'][self.data['alarms'].state=='RECUPERADO'].head(1))
        with tempfile.TemporaryDirectory() as tmp:
            result=replay(a,[],Path(tmp)/'mock.sqlite')
            self.assertEqual(result['resolucoes_bloqueadas'],1);self.assertEqual(result['novas_resolucoes'],0)
    def test_45_funnel_visual_counts_identical(self):
        visual=self.data['funnel-visual']
        for kind,source in [('entrega',self.data['funnel']),('alarmistica',self.data['alert-funnel'])]:
            actual=visual[visual.funnel_type==kind].copy()
            cols=list(source.columns)
            by=['scope','stage_order'] if 'scope' in cols else ['stage_order']
            pd.testing.assert_frame_equal(source.sort_values(by).reset_index(drop=True),actual[cols].sort_values(by).reset_index(drop=True),check_dtype=False)
    def test_46_exact_centered_geometry(self):
        v=self.data['funnel-visual']
        for _,g in v.groupby(['funnel_type','scope']):
            g=g.sort_values('stage_order').reset_index(drop=True);base=g.chains.iloc[0]
            np.testing.assert_allclose(g.top_ratio,g.chains/base)
            np.testing.assert_allclose(g.bottom_ratio.iloc[:-1],g.top_ratio.iloc[1:])
            self.assertEqual(g.bottom_ratio.iloc[-1],g.top_ratio.iloc[-1])
            self.assertTrue((g.bottom_ratio<=g.top_ratio).all())
    def test_47_svg_contract(self):
        import base64,xml.etree.ElementTree as ET
        from src.funnel_visual import points
        for r in self.data['funnel-visual'].itertuples():
            self.assertTrue(r.svg.startswith('data:image/svg+xml;base64,'))
            doc=ET.fromstring(base64.b64decode(r.svg.split(',',1)[1]))
            self.assertEqual(doc.tag,'{http://www.w3.org/2000/svg}svg')
            self.assertEqual(len(doc),1)
            vertices=[tuple(map(float,xy.split(','))) for xy in doc[0].attrib['points'].split()]
            np.testing.assert_allclose(vertices,points(r.top_ratio,r.bottom_ratio),atol=1e-5)
            self.assertAlmostEqual(vertices[0][0]+vertices[1][0],1000,places=5)
            self.assertAlmostEqual(vertices[2][0]+vertices[3][0],1000,places=5)
            self.assertNotIn('href',doc[0].attrib)
    def test_48_native_canvas_visual_binding(self):
        pages=canvas_build()
        for page,n in [(pages[1],6),(pages[8],5)]:
            shapes=[e for e in page['elements'] if 'image dataurl={getCell "svg"}' in e['expression']]
            self.assertEqual(len(shapes),n)
            for item in shapes:self.assertIn('ifmg-reliability-funnel-visual',item['expression'])
            self.assertFalse(any('progress shape=' in e['expression'] for e in page['elements']))

class CanvasSQLTests(Shared):pass
# Cada consulta individual recebe seu próprio teste, para contagem granular.
canvas_build()
def canvas_case(name,q):
    def f(self):
        result=self.db.execute(q);self.assertIsNotNone(result.description);self.assertGreater(len(result.fetchall()),0)
    return f
for i,(name,q) in enumerate(Q.items(),1):setattr(CanvasSQLTests,f'test_{i:03d}_{name.replace("-","_")}',canvas_case(name,q))
class DashboardSQLTests(Shared):pass
def dashboard_case(name,q):
    def f(self):
        local=re.sub(r'`workspace`\.`ifmg_reliability_lab`\.`(gold_[a-z_]+)`',r'\1',q)
        # SQLite stores ISO dates as strings; Spark SQL casts to DATE at runtime.
        local=local.replace('CAST(date AS DATE)','date')
        result=self.db.execute(local);self.assertIsNotNone(result.description);self.assertGreater(len(result.fetchall()),0)
    return f
for i,ds in enumerate(dashboard_build()['datasets'],1):
    setattr(DashboardSQLTests,f'test_{i:03d}_{ds["name"].replace("-","_")}',dashboard_case(ds['name'],ds['queryLines'][0]))
if __name__=='__main__':unittest.main(verbosity=2)
