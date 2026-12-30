"""Prévia estática da geometria dos funis, baseada nas mesmas contagens do Canvas."""
import json,textwrap
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,Polygon
from .funnel_visual import COLORS
def pt(n):return f'{int(n):,}'.replace(',','.')
def pct(v):return f'{v:.2f}'.replace('.',',')+'%'
def render():
    s=json.loads(Path('generated/summary.json').read_text())
    fig=plt.figure(figsize=(18,10.5),facecolor='#EDF3F7')
    ax=fig.add_axes([0,0,1,1]);ax.set_xlim(0,1800);ax.set_ylim(0,1050);ax.axis('off')
    def rect(x,y,w,h,c,edge=None):
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0,rounding_size=15",facecolor=c,edgecolor=edge or c))
    def txt(x,y,t,size=13,c='#19334B',weight='normal',ha='left'):
        ax.text(x,y,t,fontsize=size,color=c,fontweight=weight,ha=ha,va='center',fontfamily='DejaVu Sans',linespacing=1.16)
    rect(26,934,1748,91,'#11243A')
    txt(54,991,'Confiabilidade e Inteligência Preditiva de Dados',31,'white','bold')
    txt(56,958,'IFMG · DATABRICKS · ELASTIC CANVAS · ITSM SIMULADO   |   FUNIS TRAPEZOIDAIS',13,'#8FE3D6','bold')
    cards=[('Pipelines',pt(s['pipeline_count'])),('Execuções observadas',pt(s['eligible_runs'])),('Sucesso técnico',pct(s['success_rate']*100)),('SLA ponta a ponta',pct(s['funnel'][-1]['conversion_pct']))]
    for i,(label,value) in enumerate(cards):
        x=26+i*442;rect(x,819,422,99,'white');txt(x+21,886,label,13,'#597087');txt(x+21,848,value,28,'#008F83','bold')
    for x,rows,title,sub in [(26,s['funnel'],'01 · Entregas ponta a ponta','Coorte de cadeias · predecessores obrigatórios'),(910,s['alert_funnel'],'02 · Alarmística e ITSM','Coorte de eventos · deduplicação e recuperação')]:
        rect(x,83,864,715,'white')
        txt(x+23,765,title,23,'#19334B','bold')
        txt(x+23,730,sub,12,'#597087')
        ax.plot([x+22,x+842],[708,708],lw=.9,color='#D7E3E9')
        txt(x+22,689,'ETAPA',11,'#597087','bold');txt(x+436,689,'CONVERSÃO',11,'#597087','bold','center');txt(x+838,689,'QUANTIDADE E PERDAS',11,'#597087','bold','right')
        base=rows[0]['chains'];cx=x+436;max_width=370;rowh=87 if len(rows)==6 else 101
        for i,r in enumerate(rows):
            top_y=665-i*rowh;bottom_y=top_y-rowh+5
            top_width=max_width*r['chains']/base
            bottom_width=max_width*(rows[i+1]['chains'] if i+1<len(rows) else r['chains'])/base
            vertices=[(cx-top_width/2,top_y),(cx+top_width/2,top_y),(cx+bottom_width/2,bottom_y),(cx-bottom_width/2,bottom_y)]
            ax.add_patch(Polygon(vertices,closed=True,facecolor=COLORS[i],edgecolor='white',linewidth=1.0))
            mid=(top_y+bottom_y)/2
            stage=r['stage_label'][3:]
            label=str(i+1).zfill(2)+'  '+stage
            label='\n'.join(textwrap.wrap(label,width=19,break_long_words=False))
            txt(x+23,mid+3,label,13,'#19334B','bold')
            # Quantitative labels are placed outside narrow segments to keep them legible.
            txt(x+837,mid+15,pt(r['chains'])+'  |  '+pct(r['conversion_pct']),15,'#19334B','bold','right')
            txt(x+837,mid-13,'Perda: '+pt(r['loss'])+'  ·  '+pct(r['step_pct'])+' da etapa',10,'#597087','normal','right')
        last=rows[-1]
        txt(x+23,115,'Conversão final: '+pct(last['conversion_pct']),13,'#008F83','bold')
    txt(27,44,'Largura do topo = proporção exata da coorte inicial; base conecta à próxima etapa. Dados sintéticos · prévia estática, não captura nativa.',11,'#597087')
    fig.savefig('assets/previa-funis.png',dpi=145,bbox_inches='tight',pad_inches=.08);plt.close(fig)
if __name__=='__main__':render()
