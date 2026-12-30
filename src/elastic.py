"""Indexação local idempotente por snapshot; nenhum endpoint corporativo é aceito."""
import argparse,base64,hashlib,json,os,time,urllib.request,urllib.error, urllib.parse
from pathlib import Path
from .canvas import PREFIX

def env(path=Path('.env')):
    values={}
    if path.exists():
        for ln in path.read_text().splitlines():
            if ln and not ln.startswith('#') and '=' in ln:
                k,v=ln.split('=',1);values[k]=v
    return {**values,**{k:os.environ[k] for k in ('ELASTIC_PASSWORD','STACK_VERSION') if k in os.environ}}
def check_url(url):
    p=urllib.parse.urlparse(url)
    if p.scheme!='http' or p.hostname not in ('127.0.0.1','localhost','::1') or p.username or p.password or p.path not in ('','/') or p.query or p.fragment:
        raise ValueError('Use somente URL HTTP local do laboratório, sem credencial no URL.')
    return url.rstrip('/')
class Client:
    def __init__(self,url='http://127.0.0.1:9200',password=None):
        self.url=check_url(url);pw=password or env().get('ELASTIC_PASSWORD')
        if not pw: raise ValueError('Execute python -m src.bootstrap e inicie o Compose.')
        self.token='Basic '+base64.b64encode(('elastic:'+pw).encode()).decode()
    def call(self,method,path,payload=None,not_found=False,ndjson=False,kibana=False):
        body=payload if isinstance(payload,bytes) else json.dumps(payload,ensure_ascii=False,allow_nan=False).encode() if payload is not None else None
        req=urllib.request.Request(self.url+path,data=body,method=method,headers={'Authorization':self.token,'Content-Type':'application/x-ndjson' if ndjson else 'application/json','kbn-xsrf':'ifmg-lab'})
        try:
            with urllib.request.urlopen(req,timeout=35) as response: return json.loads(response.read().decode())
        except urllib.error.HTTPError as e:
            if e.code==404 and not_found:return None
            raise RuntimeError(f'{method} {path}: HTTP {e.code} {e.read(600).decode(errors="replace")}') from e
def rows_from(path):return [json.loads(ln) for ln in path.read_text(encoding='utf-8').splitlines() if ln.strip()]
DATES={'scheduled_at','observation_at','completed_at','event_at','alert_at'}
def mapping(rows):
    keys=sorted(set().union(*(r.keys() for r in rows)))
    result={}
    for key in keys:
        vals=[r[key] for r in rows if r.get(key) is not None]
        if key in DATES: typ='date'
        elif vals and all(isinstance(v,bool) for v in vals):typ='boolean'
        elif vals and all(isinstance(v,int) and not isinstance(v,bool) for v in vals):typ='long'
        elif vals and all(isinstance(v,(int,float)) and not isinstance(v,bool) for v in vals):typ='double'
        elif key in ('sla_risk','failure_risk','silhouette'):typ='double'
        else:typ='keyword'
        result[key]={'type':typ}
        if typ=='keyword':result[key]['ignore_above']=32766
    return {'dynamic':'strict','properties':result}
def bulk_body(index,rows,start=0):
    parts=[]
    for i,row in enumerate(rows,start):
        parts.extend([json.dumps({'index':{'_index':index,'_id':str(i)}}),json.dumps(row,ensure_ascii=False,allow_nan=False)])
    return ('\n'.join(parts)+'\n').encode()
def verify_manifest(root):
    manifest=json.loads((root/'manifest.json').read_text())
    for name,digest in manifest.items():
        if Path(name).name!=name or not name.endswith('.jsonl') or hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Manifesto inválido: {name}')
    return manifest
def load(client,root):
    # Guarda explícita; não escrever mesmo em cluster local não identificado como laboratório.
    info=client.call('GET','/')
    if info.get('cluster_name')!='ifmg-reliability-lab':raise RuntimeError('Cluster diferente do definido para o laboratório. Nada foi gravado.')
    manifest=verify_manifest(root); swaps=[]; audit={}
    for filename,digest in manifest.items():
        dataset=filename[:-6];alias=PREFIX+dataset; physical=alias+'-v'+digest[:12]
        rows=rows_from(root/filename)
        existing=client.call('GET','/'+physical,not_found=True)
        if existing is None:
            client.call('PUT','/'+physical,{'settings':{'number_of_shards':1,'number_of_replicas':0},'mappings':mapping(rows)})
        else:
            old=existing[physical]['mappings']['properties']; expected=mapping(rows)['properties']
            if old!=expected: raise RuntimeError(f'Mapping já existente difere: {physical}')
        for start in range(0,len(rows),500):
            result=client.call('POST','/_bulk',bulk_body(physical,rows[start:start+500],start),ndjson=True)
            if result.get('errors'):raise RuntimeError(f'Falha bulk: {physical}')
        client.call('POST','/'+physical+'/_refresh')
        count=client.call('GET','/'+physical+'/_count')['count']
        if count!=len(rows):raise RuntimeError(f'Contagem incompatível: {physical}')
        prev=client.call('GET','/_alias/'+alias,not_found=True) or {}
        if physical not in prev or len(prev)!=1:
            swaps += [{'remove':{'index':i,'alias':alias}} for i in prev]
            swaps += [{'add':{'index':physical,'alias':alias}}]
        audit[alias]=count
    if swaps:client.call('POST','/_aliases',{'actions':swaps})
    return audit
def check_queries(client,queries):
    result={}
    for name,q in queries.items():
        response=client.call('POST','/_sql',{'query':q,'fetch_size':1000})
        if response.get('cursor'):raise RuntimeError('Consulta excedeu o limite de 1000: '+name)
        if not response.get('columns'):raise RuntimeError('Sem colunas: '+name)
        result[name]=len(response.get('rows',[]))
    return result
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--output',default='generated',type=Path);ap.add_argument('--url',default='http://127.0.0.1:9200');ap.add_argument('--verify-only',action='store_true')
    args=ap.parse_args();cl=Client(args.url)
    if not args.verify_only:print(json.dumps(load(cl,args.output),indent=2))
    print(json.dumps(check_queries(cl,json.loads(Path('kibana/consultas.json').read_text())),indent=2))
