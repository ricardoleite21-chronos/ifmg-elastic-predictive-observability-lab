"""Gera regras de consulta ES|QL para Kibana e instalação local opcional."""
import argparse,json,uuid
from pathlib import Path
from .elastic import Client
from .canvas import PREFIX
RULES={
 'risco-preditivo':('Risco preditivo de falha ou SLA',['RISCO_PREDITIVO']),
 'dependencia':('Dependência de execução',['DEPENDENCIA']),
 'falha':('Falha confirmada de workflow',['FALHA_EXECUCAO']),
 'sla':('Atraso confirmado',['ATRASO_SLA']),
 'freshness':('Ausência de atualização Gold ou dashboard',['AUSENCIA_ATUALIZACAO']),
 'sem-terminal':('Execução sem terminal',['SEM_TERMINAL']),
 'qualidade':('Validação de qualidade reprovada',['QUALIDADE']),
}
def build():
    rules={}
    for slug,(title,signals) in RULES.items():
        cond=' OR '.join('signal == '+json.dumps(s) for s in signals)
        query=f'FROM {PREFIX}alarms | WHERE state == "ATIVO" AND ({cond}) | KEEP alert_id, alert_at, pipeline_id, run_id, system, severity, signal | LIMIT 1000'
        rules[slug]={'name':'IFMG LAB | '+title,'rule_type_id':'.es-query','consumer':'stackAlerts',
                     'schedule':{'interval':'5m'},'tags':['ifmg-lab','sintetico'],
                     'params':{'searchType':'esqlQuery','esqlQuery':{'esql':query},'timeField':'alert_at',
                               'timeWindowSize':48,'timeWindowUnit':'h','size':0,'thresholdComparator':'>','threshold':[0]},
                     'actions':[]}
    return rules
def write(root=Path('kibana/regras')):
    root.mkdir(parents=True,exist_ok=True);rules=build()
    for k,v in rules.items():(root/(k+'.json')).write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
    return rules
def install(rules):
    es=Client(); assert es.call('GET','/').get('cluster_name')=='ifmg-reliability-lab','Cluster fora do laboratório'
    kb=Client('http://127.0.0.1:5601')
    for slug,rule in rules.items():
        rid=str(uuid.uuid5(uuid.NAMESPACE_URL,'ifmg-lab/rule/'+slug));path='/api/alerting/rule/'+rid
        old=kb.call('GET',path,not_found=True)
        if old: print('Já existe, preservada: '+slug);continue
        result=kb.call('POST',path,rule)
        if result.get('id')!=rid:raise RuntimeError('Resposta não confirmou o ID da regra')
        print('Criada sem conectores externos: '+slug)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--apply-local',action='store_true');a=ap.parse_args()
    r=write();print(f'{len(r)} regras de laboratório geradas')
    if a.apply_local:install(r)
