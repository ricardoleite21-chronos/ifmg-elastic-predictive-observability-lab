"""Deterministic offline ServiceNow-style incident payload and lifecycle simulator."""
import hashlib, json, sqlite3
from pathlib import Path

def correlation(run_id, signal):
    # One incident for a pipeline delivery/risk class, regardless of repeated alert.
    return 'ifmg-lab-'+hashlib.sha256(f'{run_id}|{signal}'.encode()).hexdigest()[:24]

class MockITSM:
    def __init__(self, filename=':memory:'):
        self.db=sqlite3.connect(filename)
        self.db.row_factory=sqlite3.Row
        self.db.execute('CREATE TABLE IF NOT EXISTS incident (correlation_id TEXT PRIMARY KEY, number TEXT UNIQUE, status TEXT, payload TEXT, repeats INTEGER DEFAULT 0, closure_evidence TEXT)')
    def upsert(self, payload):
        key=payload['correlation_id']
        row=self.db.execute('SELECT number FROM incident WHERE correlation_id=?',(key,)).fetchone()
        if row:
            self.db.execute('UPDATE incident SET repeats=repeats+1 WHERE correlation_id=?',(key,)); self.db.commit()
            return row['number'],False
        num='SIM-INC-'+key[-10:].upper()
        self.db.execute('INSERT INTO incident VALUES(?,?,?,?,?,?)',(key,num,'OPEN',json.dumps(payload,sort_keys=True),0,None));self.db.commit()
        return num,True
    def resolve(self,key,proof):
        if not proof or not str(proof).strip(): raise ValueError('Resolution requires evidence')
        cur=self.db.execute("UPDATE incident SET status='RESOLVED',closure_evidence=? WHERE correlation_id=?",(proof,key));self.db.commit()
        if cur.rowcount!=1: raise KeyError(key)
    def rows(self):
        return [dict(r) for r in self.db.execute('SELECT * FROM incident ORDER BY number')]
    def close(self): self.db.close()

def build_payload(r,signal,severity):
    return {'correlation_id':correlation(r['run_id'],signal),'short_description':f'[LAB] {signal} | {r["pipeline_id"]}',
      'description':f'Pipeline fictício {r["pipeline_id"]}, domain {r["domain"]}, system {r["system"]}. Revise as evidências antes de escalonar ou reprocessar.',
      'category':'software','subcategory':'data_pipeline','impact':'1' if severity=='ALTA' else '2','urgency':'2',
      'assignment_group':'LAB CONFIABILIDADE DE DADOS','u_pipeline_id':r['pipeline_id'],'u_signal':signal,'u_run_id':r['run_id']}
