"""Gera dashboard nativo Databricks AI/BI e dados portáveis para Volume."""
import argparse,json,re,shutil
from pathlib import Path
TABLES=['raw','forecast','metrics','confusion','thresholds','profiles','cluster-metrics','quality','alarms','tickets','events','alert-funnel','catalog','funnel']
SCHEMA='ifmg_reliability_lab'
def build(catalog='workspace'):
    if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',catalog):raise ValueError('Catálogo inválido')
    ns=f'`{catalog}`.`{SCHEMA}`'
    ds=[]; pages=[]
    def dataset(name,label,q):
        q=re.sub(r'(?i)\b(FROM|JOIN)\s+(gold_[a-z_]+)\b',lambda m:m.group(1)+' '+ns+'.`'+m.group(2)+'`',q)
        ds.append({'name':name,'displayName':label,'queryLines':[q]})
        return name
    def text(name,lines,x,y,w=12,h=2):
        return {'widget':{'name':name,'multilineTextboxSpec':{'lines':lines}},'position':{'x':x,'y':y,'width':w,'height':h}}
    def widget(name,dsn,title,fields,kind,enc,x,y,w,h):
        return {'widget':{'name':name,'queries':[{'name':'main_query','query':{'datasetName':dsn,'fields':[{'name':f,'expression':f'`{f}`'} for f in fields],'disaggregated':True}}],
          'spec':{'version':2 if kind in ('table','counter') else 3,'widgetType':kind,'encodings':enc,'frame':{'showTitle':True,'title':title}}},
          'position':{'x':x,'y':y,'width':w,'height':h}}
    def counter(name,q,title,x,y,pct=False):
        d=dataset(name,title,q); fmt={'type':'number-percent' if pct else 'number-plain','decimalPlaces':{'type':'max','places':2 if pct else 0}}
        return widget(name,d,title,['v'],'counter',{'value':{'fieldName':'v','displayName':title,'format':fmt}},x,y,3,3)
    def chart(name,q,title,xd,yd,x,y,w,h,kind='bar',xs='categorical',pct=False):
        d=dataset(name,title,q); yenc={'fieldName':yd,'scale':{'type':'quantitative'},'displayName':'Taxa' if pct else 'Quantidade'}
        if pct:yenc['format']={'type':'number-percent','decimalPlaces':{'type':'max','places':1}}
        return widget(name,d,title,[xd,yd],kind,{'x':{'fieldName':xd,'scale':{'type':xs},'displayName':'Dia' if kind=='line' else 'Categoria'},'y':yenc},x,y,w,h)
    def table(name,q,title,fields,x,y,w,h):
        d=dataset(name,title,q)
        return widget(name,d,title,list(fields),'table',{'columns':[{'fieldName':f,'displayName':label} for f,label in fields.items()]},x,y,w,h)
    L=[text('header-executivo',['## Confiabilidade e inteligência operacional\n','Histórico sintético · IFMG · As taxas se referem à coorte observada.'],0,0,12,2)]
    L += [
      counter('execucoes','SELECT SUM(runs) AS v FROM gold_daily','Execuções observadas',0,2),
      counter('sucesso','SELECT 1.0*SUM(successes)/SUM(runs) AS v FROM gold_daily','Sucesso técnico',3,2,True),
      counter('sla-cadeia','SELECT AVG(sla_valid) AS v FROM gold_chains','SLA ponta a ponta',6,2,True),
      counter('gold-ok','SELECT SUM(gold_valid) AS v FROM gold_chains','Gold validada',9,2)]
    L += [
      chart('trend','SELECT CAST(date AS DATE) AS dia, success_rate AS taxa FROM gold_daily ORDER BY date','Taxa de sucesso por dia','dia','taxa',0,5,7,6,'line','temporal',True),
      chart('produto','SELECT produto,taxa_sla FROM gold_products ORDER BY taxa_sla','SLA por produto de dados','produto','taxa_sla',7,5,5,6,pct=True),
      table('semana','SELECT periodo,execucoes,sucessos,falhas,violacoes,taxa_sucesso FROM gold_weekly ORDER BY periodo', 'Comparativo semanal',
          {'periodo':'Período','execucoes':'Execuções','sucessos':'Sucessos','falhas':'Falhas','violacoes':'SLA violado','taxa_sucesso':'Taxa (fração)'},0,11,12,5)]
    pages.append({'name':'visao-executiva','displayName':'Visão executiva','pageType':'PAGE_TYPE_CANVAS','layoutVersion':'GRID_V1','layout':L})
    D=[text('header-entrega',['## Entrega ponta a ponta\n','Cadeia única: não há sucesso a jusante sem validação de predecessores.'],0,0,12,2)]
    D += [
      counter('scheduled','SELECT COUNT(*) AS v FROM gold_chains','Cadeias programadas',0,2),
      counter('silver-ok','SELECT SUM(silver_valid) AS v FROM gold_chains','Silver validada',3,2),
      counter('dash-ok','SELECT SUM(dashboard_valid) AS v FROM gold_chains','Dashboard disponível',6,2),
      counter('on-time','SELECT SUM(sla_valid) AS v FROM gold_chains','Dentro do SLA',9,2),
      chart('funnel','SELECT stage_label,chains FROM gold_funnel WHERE scope=\'Todos os produtos\' ORDER BY stage_order','Conversão por etapa (funil)','stage_label','chains',0,5,7,6),
      chart('blockers',"SELECT first_blocker AS camada, COUNT(*) AS n FROM gold_chains WHERE first_blocker <> 'Nenhuma' GROUP BY first_blocker ORDER BY n DESC",'Primeira etapa bloqueadora','camada','n',7,5,5,6),
      table('detail-funnel',"SELECT stage_label,chains,loss,conversion_pct,step_pct FROM gold_funnel WHERE scope='Todos os produtos' ORDER BY stage_order",'Perdas e conversões',
          {'stage_label':'Etapa','chains':'Cadeias','loss':'Perda','conversion_pct':'Conversão %','step_pct':'Conversão etapa %'},0,11,12,6)]
    pages.append({'name':'entrega','displayName':'Entrega ponta a ponta','pageType':'PAGE_TYPE_CANVAS','layoutVersion':'GRID_V1','layout':D})
    I=[text('header-risco',['## Risco, qualidade e correlação\n','Previsões do cenário; sinais priorizam investigação humana.'],0,0,12,2)]
    I+=[
      counter('forecast_total','SELECT COUNT(*) AS v FROM gold_forecast','Previsões',0,2),
      counter('forecast_risk',"SELECT COUNT(*) AS v FROM gold_forecast WHERE risk_band <> 'Abaixo do limiar'",'Risco sinalizado',3,2),
      counter('alarm_total','SELECT COUNT(*) AS v FROM gold_alarms','Alertas únicos',6,2),
      counter('itsm_recovered',"SELECT COUNT(*) AS v FROM gold_tickets WHERE status='RESOLVED'",'Recuperações validadas',9,2),
      table('prioridades','SELECT pipeline_id,system,risk_band,initial_fail_risk,sla_miss_risk FROM gold_forecast ORDER BY review_priority DESC LIMIT 20','Prioridades de avaliação',
        {'pipeline_id':'Pipeline','system':'Camada','risk_band':'Risco','initial_fail_risk':'Falha (fração)','sla_miss_risk':'SLA (fração)'},0,5,7,7),
      table('data_quality','SELECT check_name,`count` AS quantidade,status FROM gold_quality','Qualidade da telemetria',
        {'check_name':'Regra','quantidade':'Quantidade','status':'Estado'},7,5,5,7),
      table('alert-funnel','SELECT stage_label,chains,loss,conversion_pct FROM gold_alert_funnel ORDER BY stage_order','Funil de alarmística',
        {'stage_label':'Etapa','chains':'Quantidade','loss':'Perdas','conversion_pct':'Conversão %'},0,12,12,6)]
    pages.append({'name':'inteligencia','displayName':'Risco e qualidade','pageType':'PAGE_TYPE_CANVAS','layoutVersion':'GRID_V1','layout':I})
    return {'datasets':ds,'pages':pages,'uiSettings':{'theme':{'canvasBackgroundColor':{'light':'#EDF3F7','dark':'#11243A'},'widgetBackgroundColor':{'light':'#FFFFFF','dark':'#19334B'},'fontColor':{'light':'#19334B','dark':'#EDF3F7'},'visualizationColors':['#008F83','#2477B3','#D38C21','#B24B4B','#5AA441','#735CB0'],'widgetHeaderAlignment':'LEFT'}}}
def write(catalog='workspace',root=Path('databricks'),generated=Path('generated')):
    d=root/'dashboards';d.mkdir(exist_ok=True,parents=True)
    doc=build(catalog);(d/'confiabilidade-preditiva.lvdash.json').write_text(json.dumps(doc,indent=2,ensure_ascii=False),encoding='utf-8')
    inp=root/'input';inp.mkdir(exist_ok=True)
    for name in TABLES:shutil.copy2(generated/(name+'.jsonl'),inp/(name+'.jsonl'))
    print(f'{len(doc["pages"])} páginas Databricks; {len(doc["datasets"])} datasets; {len(TABLES)} arquivos para Volume')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--catalogo',default='workspace');a=p.parse_args();write(a.catalogo)
