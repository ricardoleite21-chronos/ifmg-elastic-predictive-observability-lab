"""Workpads nativos do Kibana Canvas a partir de expressões documentadas."""
import json,uuid
from pathlib import Path
PREFIX='ifmg-reliability-'
Q={}
W,H=1920,1080
NAVY='#11243A'; INK='#19334B'; LIGHT='#EDF3F7'; TEAL='#008F83'; LIME='#5AA441'; BLUE='#2477B3'; AMBER='#D38C21'; RED='#B24B4B'; WHITE='#FFFFFF'; GRAY='#597087'
PALETTE='palette "#008F83" "#2477B3" "#D38C21" "#B24B4B" "#5AA441" "#735CB0"'
STAMP='2026-12-30T00:00:00.000Z'
def j(s): return json.dumps(s,ensure_ascii=False)
def uid(kind,key): return f'{kind}-{uuid.uuid5(uuid.NAMESPACE_URL,"ricardo-ifmg/"+kind+"/"+key)}'
def sql(name,index,body):
    q=body.replace('@INDEX',f'"{PREFIX}{index}"')
    assert name not in Q or Q[name]==q;Q[name]=q;return f'essql query={j(q)} count=1000'
def font(size=25,color=INK,align='left',weight='normal'):
    return '{font family="Inter, Arial, sans-serif" size='+str(size)+' color="'+color+'" align="'+align+'" weight="'+weight+'"}'
def render(bg=WHITE,border=True):
    return ' | render containerStyle={containerStyle backgroundColor="'+bg+'" borderRadius="12px" padding="12px"'+(' border="1px solid #CCD8E1"' if border else '')+'}'
def element(key,expr,x,y,w,h):
    return {'id':uid('element',key),'position':{'left':x,'top':y,'width':w,'height':h,'angle':0},'expression':expr,'filter':None}
def md(p,key,text,x,y,w,h,size=22,color=INK,bg=WHITE,align='left',weight='normal'):
    p['elements'].append(element(p['id']+key,f'markdown {j(text)} font={font(size,color,align,weight)}'+render(bg,False),x,y,w,h))
def metric(p,key,label,index,body,x,y,w=430,h=158,fmt='0,0',color=TEAL):
    exp=sql(key,index,body)+' | getCell "v" | metric '+j(label)+' metricFont='+font(49,color,'center','bold')+' labelFont='+font(19,GRAY,'center')+' metricFormat='+j(fmt)+render()
    p['elements'].append(element(p['id']+key,exp,x,y,w,h))
def table(p,key,label,index,query,x,y,w,h,per=10):
    md(p,key+'heading',label,x,y,w,51,24,INK,WHITE,weight='bold')
    exp=sql(key,index,query)+' | table paginate=true perPage='+str(per)+' font='+font(16,INK)+render()
    p['elements'].append(element(p['id']+key,exp,x,y+52,w,h-52))
def chart(p,key,label,index,query,x,y,w,h,xd,yd,kind='bar',color=None):
    md(p,key+'heading',label,x,y,w,51,24,INK,WHITE,weight='bold')
    sty={'bar':'bars=0.65 lines=0 points=0','line':'bars=0 lines=2 points=0','scatter':'bars=0 lines=0 points=4'}[kind]
    exp=sql(key,index,query)+' | pointseries x='+j(xd)+' y='+j(yd)+((' color='+j(color)) if color else '')+' | plot defaultStyle={seriesStyle '+sty+'} legend='+('"ne"' if color else 'false')+' font='+font(14,INK)+' palette={'+PALETTE+'}'+render()
    p['elements'].append(element(p['id']+key,exp,x,y+52,w,h-52))
def page(n,title,subtitle):
    p={'id':uid('page',str(n)),'style':{'background':LIGHT},'elements':[],'groups':[]}
    md(p,'title',f'{n:02d}  |  {title}',32,25,1856,62,31,WHITE,NAVY,weight='bold')
    md(p,'subtitle',subtitle,32,96,1856,70,21,GRAY,LIGHT)
    md(p,'footer','IFMG · Laboratório independente · Dados 100% sintéticos · '+str(n).zfill(2),32,1020,1856,40,16,GRAY,LIGHT)
    return p
def cards(p,specs):
    for i,(key,label,index,query,fmt,color) in enumerate(specs): metric(p,key,label,index,query,32+i*466,176,444,150,fmt,color)
def panel_table_chart(p,table_details,chart_details):
    """Render a table and chart side by side using their query specifications."""
    table(p,*table_details,32,348,908,648)
    key,label,index,query,xd,yd,*options=chart_details
    chart(p,key,label,index,query,962,348,926,648,xd,yd,*options)
def compact_metric(p,key,label,body,x,y,w,h,fmt='0,0',color=INK):
    exp=sql(key,'funnel-visual',body)+' | getCell "v" | metric '+j(label)+' metricFont='+font(36,color,'center','bold')+' labelFont='+font(16,GRAY,'center')+' metricFormat='+j(fmt)+render()
    p['elements'].append(element(p['id']+key,exp,x,y,w,h))
def funnel(p,index,stages,scope):
    kind='entrega' if index=='funnel' else 'alarmistica'
    label_map=['Programadas','Bronze validada','Silver validada','Gold validada','Dashboard disponível','Dentro do SLA'] if scope else ['Eventos avaliados','Alertas válidos','Incidentes correlacionados','Diagnósticos com evidência','Recuperações validadas']
    # O funil é um conjunto de segmentos SVG calculados sobre contagens exatas.
    # A largura da base de cada segmento é a largura do topo do seguinte.
    # Número, conversão e perda usam consultas independentes ao mesmo snapshot.
    row_height=124 if stages==6 else 142
    md(p,index+'labels','ETAPA · COORTE',32,164,366,48,20,GRAY,LIGHT,weight='bold')
    md(p,index+'shape_title','FUNIL DE CONVERSÃO',398,164,770,48,20,GRAY,LIGHT,align='center',weight='bold')
    md(p,index+'metrics_title','VOLUME · CONVERSÃO · PERDA',1192,164,696,48,20,GRAY,LIGHT,align='center',weight='bold')
    for i in range(1,stages+1):
        y=222+(i-1)*row_height
        cond=" WHERE scope='Todos os produtos' AND funnel_type='"+kind+"' AND stage_order="+str(i)
        name=index+'-shape-'+str(i)
        md(p,index+'label'+str(i),str(i).zfill(2)+'  '+label_map[i-1],32,y+6,350,row_height-18,24,INK,WHITE,weight='bold')
        exp=sql(name,'funnel-visual','SELECT svg FROM @INDEX'+cond)+' | image dataurl={getCell "svg"} mode="stretch" | render containerStyle={containerStyle backgroundColor="transparent" padding="0px"}'
        p['elements'].append(element(p['id']+name,exp,410,y,730,row_height-6))
        for suffix,label,value,x,w,fmt,col in [
            ('count','Quantidade','chains',1180,218,'0,0',INK),
            ('pct','Acumulada','conversion_pct/100.0',1410,218,'0.0%',TEAL),
            ('loss','Perda','loss',1640,248,'0,0',RED)]:
            compact_metric(p,index+suffix+str(i),label,'SELECT '+value+' AS v FROM @INDEX'+cond,x,y+6,w,row_height-18,fmt,col)
    if stages==5:md(p,'extra','Recuperação = execução com sucesso e entrega validada. A largura é proporcional à coorte inicial.',32,948,1856,55,19,GRAY,LIGHT)
    else:md(p,'extra','A largura do topo de cada faixa representa a conversão acumulada da etapa. A base conecta à etapa seguinte.',32,970,1856,35,16,GRAY,LIGHT)
def build():
    Q.clear()
    p1=page(1,'Confiabilidade executiva','Janela histórica fechada. Execuções observadas excluem cancelamentos, concorrência e ausência de terminal.')
    cards(p1,[
      ('total','Execuções observadas','runs',"SELECT COUNT(*) AS v FROM @INDEX WHERE final_status IN ('SUCCESS','FAILED')",'0,0',TEAL),
      ('succ','Sucesso técnico','runs',"SELECT AVG(success_flag) AS v FROM @INDEX WHERE final_status IN ('SUCCESS','FAILED')",'0.0%',TEAL),
      ('sla','SLA das execuções','runs',"SELECT 1-AVG(sla_miss) AS v FROM @INDEX WHERE final_status IN ('SUCCESS','FAILED')",'0.0%',BLUE),
      ('missing','Sem terminal','runs','SELECT SUM(missing_flag) AS v FROM @INDEX','0,0',RED)])
    table(p1,'weekly','Comparação das últimas duas semanas','periods',"SELECT period, SUM(runs) AS execucoes, SUM(successes) AS sucessos, SUM(final_failures) AS falhas, SUM(sla_misses) AS violacoes FROM @INDEX WHERE period IN ('Atual 7d','Anterior 7d') GROUP BY period ORDER BY period",32,348,908,648)
    chart(p1,'trend','Evolução diária de sucesso técnico','daily','SELECT "date" AS dia, success_rate*100 AS taxa FROM @INDEX ORDER BY dia',962,348,926,648,'dia','max(taxa)','line')
    p2=page(2,'Funil de entrega ponta a ponta','Coorte de cadeia/dia. Uma etapa somente conta se todos os predecessores passaram e a entrega foi validada.')
    funnel(p2,'funnel',6,True)
    p3=page(3,'Inteligência preditiva','Pontuações pré-execução simuladas. Limiar escolhido na validação temporal; não representam probabilidades calibradas.')
    cards(p3,[('fc','Execuções previstas','forecast','SELECT COUNT(*) AS v FROM @INDEX','0,0',TEAL),
      ('risk','Acima de algum limiar','forecast',"SELECT COUNT(*) AS v FROM @INDEX WHERE risk_band <> 'Abaixo do limiar'",'0,0',AMBER),
      ('risk_gold','Gold com risco','forecast',"SELECT COUNT(*) AS v FROM @INDEX WHERE system='Gold' AND risk_band <> 'Abaixo do limiar'",'0,0',RED),
      ('risk_sla','Risco médio de SLA','forecast','SELECT AVG(sla_miss_risk) AS v FROM @INDEX','0.0%',BLUE)])
    table(p3,'risk_top','Prioridades de revisão (não executar reparo)','forecast','SELECT pipeline_id AS fluxo, system AS camada, risk_band AS risco, initial_fail_risk AS falha, sla_miss_risk AS sla FROM @INDEX ORDER BY review_priority DESC LIMIT 20',32,348,1080,648)
    chart(p3,'risk_bins','Distribuição de riscos','forecast','SELECT risk_band AS faixa, COUNT(*) AS quantidade FROM @INDEX GROUP BY risk_band ORDER BY quantidade DESC',1132,348,756,648,'faixa','max(quantidade)','bar')
    p4=page(4,'Impacto Gold e dashboards','Bloqueio inicial na cadeia de entrega; sucesso isolado a jusante não representa uma entrega concluída.')
    cards(p4,[('gold_ch','Cadeias com Gold validada','chains','SELECT SUM(gold_valid) AS v FROM @INDEX','0,0',TEAL),
      ('dash_ch','Dashboard disponível','chains','SELECT SUM(dashboard_valid) AS v FROM @INDEX','0,0',BLUE),
      ('chain_sla','SLA ponta a ponta','chains','SELECT AVG(sla_valid) AS v FROM @INDEX','0.0%',TEAL),
      ('independent','Sucesso isolado após bloqueio','chains','SELECT SUM(downstream_independent_success) AS v FROM @INDEX','0,0',AMBER)])
    table(p4,'domain_impact','Confiabilidade por produto','chains','SELECT domain AS produto, COUNT(*) AS cadeias, SUM(gold_valid) AS gold, SUM(dashboard_valid) AS dashboard, SUM(sla_valid) AS no_prazo FROM @INDEX GROUP BY domain ORDER BY no_prazo',32,348,1000,648)
    chart(p4,'blocker','Primeira etapa bloqueadora','chains',"SELECT first_blocker AS camada, COUNT(*) AS quantidade FROM @INDEX WHERE first_blocker <> 'Nenhuma' GROUP BY first_blocker ORDER BY quantidade DESC",1052,348,836,648,'camada','max(quantidade)')
    p5=page(5,'Incidentes e investigação','Famílias de erro simuladas são hipóteses/evidências de laboratório, não RCA inferida nem recomendação de retry cego.')
    cards(p5,[('initial_fail','Falhas iniciais','runs','SELECT SUM(initial_fail) AS v FROM @INDEX','0,0',RED),
      ('final_fail','Falhas finais','runs','SELECT SUM(failure_flag) AS v FROM @INDEX','0,0',RED),
      ('retry','Reprocessamentos tentados','runs','SELECT SUM(retry_attempted) AS v FROM @INDEX','0,0',AMBER),
      ('recovered','Recuperações por retry','runs','SELECT SUM(retry_recovered) AS v FROM @INDEX','0,0',TEAL)])
    table(p5,'incident_rows','Últimas falhas iniciais (evidência)','incidents','SELECT "date" AS dia, pipeline_id AS fluxo, system AS camada, error_family AS familia, final_status AS estado, repair_candidate AS candidato FROM @INDEX ORDER BY "date" DESC LIMIT 30',32,348,1156,648)
    chart(p5,'error_family','Recorrência por família','incidents','SELECT error_family AS familia, COUNT(*) AS quantidade FROM @INDEX GROUP BY error_family ORDER BY quantidade DESC',1208,348,680,648,'familia','max(quantidade)')
    p6=page(6,'Perfis e comportamentos','Agrupamento exploratório de pipelines históricos. PCA para visualização; DBSCAN identifica ruído, não prova incidente.')
    cards(p6,[('profiles','Pipelines analisados','profiles','SELECT COUNT(*) AS v FROM @INDEX','0,0',TEAL),
      ('kmeans_n','Grupos K-Means','cluster-metrics',"SELECT clusters AS v FROM @INDEX WHERE algorithm='K-Means'",'0,0',BLUE),
      ('dbnoise','Pipelines classificados como ruído','cluster-metrics',"SELECT noise AS v FROM @INDEX WHERE algorithm='DBSCAN'",'0,0',AMBER),
      ('pca','Variância explicada PCA','cluster-metrics',"SELECT pca_variance AS v FROM @INDEX WHERE algorithm='K-Means'",'0.0%',TEAL)])
    table(p6,'cluster_table','Avaliação dos agrupamentos','cluster-metrics','SELECT algorithm AS algoritmo, clusters AS grupos, noise AS ruido, silhouette AS silhueta FROM @INDEX ORDER BY algoritmo',32,348,780,648)
    chart(p6,'pca_scatter','PCA: dois componentes por grupo','profiles','SELECT pipeline_id, pc1, pc2, kmeans_cluster AS grupo FROM @INDEX',832,348,1056,648,'pc1','pc2','scatter','grupo')
    p7=page(7,'Validação dos modelos','Treino, validação e teste em períodos distintos. F1 no conjunto de validação seleciona modelo e limiar; métricas abaixo são do teste.')
    cards(p7,[('f1_fail','F1 falha (modelo escolhido)','metrics',"SELECT f1 AS v FROM @INDEX WHERE target='initial_fail' AND selected=1",'0.0%',TEAL),
      ('recall_fail','Recall falha','metrics',"SELECT recall AS v FROM @INDEX WHERE target='initial_fail' AND selected=1",'0.0%',BLUE),
      ('f1_sla','F1 SLA (modelo escolhido)','metrics',"SELECT f1 AS v FROM @INDEX WHERE target='sla_miss' AND selected=1",'0.0%',TEAL),
      ('auc_sla','ROC-AUC SLA','metrics',"SELECT roc_auc AS v FROM @INDEX WHERE target='sla_miss' AND selected=1",'0.0%',BLUE)])
    table(p7,'ml_metrics','Comparação no teste reservado','metrics','SELECT target_label AS alvo, model AS modelo, precision AS precisao, recall, f1, roc_auc, brier, selected AS escolhido FROM @INDEX ORDER BY alvo, modelo',32,348,1100,648)
    table(p7,'confusion','Matriz de confusão (TN, FP, FN, TP)','confusion','SELECT target_label AS alvo, cell AS celula, "count" AS quantidade FROM @INDEX WHERE selected=1 ORDER BY alvo, celula',1152,348,736,648,8)
    p8=page(8,'Qualidade e governança','Quarentena, deduplicação e imputação mediana ajustada unicamente no treino. Nenhuma credencial corporativa.')
    cards(p8,[('raw_count','Linhas brutas','raw','SELECT COUNT(*) AS v FROM @INDEX','0,0',BLUE),
      ('curated','Registros curados','runs','SELECT COUNT(*) AS v FROM @INDEX','0,0',TEAL),
      ('null','Células nulas para imputação','quality',"SELECT \"count\" AS v FROM @INDEX WHERE check_name='Células nulas (imputação no treino)'",'0,0',AMBER),
      ('valid','Entregas aprovadas','runs','SELECT SUM(validation_pass) AS v FROM @INDEX','0,0',TEAL)])
    table(p8,'quality_report','Resultados das regras de qualidade','quality','SELECT check_name AS regra, "count" AS quantidade, status AS estado FROM @INDEX',32,348,1020,648)
    table(p8,'split','Rastreabilidade dos períodos e escolha de limiar','thresholds','SELECT target AS alvo, model AS modelo, train_end AS fim_treino, validation_end AS fim_validacao, test_start AS inicio_teste, test_end AS fim_teste FROM @INDEX',1072,348,816,648)
    p9=page(9,'Alarmística e ITSM','Funil de eventos avaliados, alertas válidos, correlação de incidentes, diagnóstico simulado e recuperação validada.')
    funnel(p9,'alert-funnel',5,False)
    return [p1,p2,p3,p4,p5,p6,p7,p8,p9]
def workpad(name,pages,key):
    return {'id':uid('workpad',key),'name':name,'width':W,'height':H,'page':0,'pages':pages,'colors':[NAVY,TEAL,BLUE,AMBER,RED],
            'assets':{},'@created':STAMP,'@timestamp':STAMP,'isWriteable':True}
def generate_files(root=Path('kibana')):
    pages=build(); root.mkdir(exist_ok=True,parents=True)
    for filename,doc in [('confiabilidade-preditiva.canvas.json',workpad('Confiabilidade e Inteligência Preditiva | IFMG',pages,'main')),
        ('funil-entregas.canvas.json',workpad('Funil de entregas | Databricks',pages[1:2],'delivery')),
        ('funil-alarmistica.canvas.json',workpad('Funil de alarmística | ServiceNow simulado',pages[8:9],'alerts'))]:
        (root/filename).write_text(json.dumps(doc,indent=2,ensure_ascii=False),encoding='utf-8')
    (root/'consultas.json').write_text(json.dumps(Q,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'{len(pages)} páginas, {sum(len(x["elements"]) for x in pages)} elementos, {len(Q)} consultas')
if __name__=='__main__': generate_files()
