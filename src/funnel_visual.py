"""Geometria proporcional dos funis: segmentos SVG por estágio, sem alterar métricas."""
from __future__ import annotations
import base64
from xml.sax.saxutils import escape
import pandas as pd

COLORS=['#156A87','#087F8C','#138C95','#2477B3','#345B90','#19334B']
def points(top,bottom,width=1000,height=100):
    """Top/bottom are exact counts divided by original cohort; center preserved."""
    if not 0<=bottom<=top<=1:raise ValueError('Segmento não monotônico')
    return [(width*(1-top)/2,0),(width*(1+top)/2,0),
            (width*(1+bottom)/2,height),(width*(1-bottom)/2,height)]
def svg(top,bottom,color):
    xy=' '.join(f'{x:.6f},{y:.6f}' for x,y in points(top,bottom))
    # Fixed geometry coordinate system; no remote resources, scripting or user HTML.
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="100" viewBox="0 0 1000 100" preserveAspectRatio="none"><polygon points="{xy}" fill="{escape(color)}"/></svg>'
def as_data_url(document):
    return 'data:image/svg+xml;base64,'+base64.b64encode(document.encode('utf-8')).decode('ascii')
def build_visual(delivery,alerts):
    out=[]
    for kind,scope,g in [('entrega',scope,g) for scope,g in delivery.groupby('scope')]+[('alarmistica','Todos os produtos',alerts)]:
        g=g.sort_values('stage_order').reset_index(drop=True);base=int(g.chains.iloc[0])
        if base<=0:raise ValueError('Coorte vazia')
        for idx,row in g.iterrows():
            count=int(row.chains);next_count=int(g.chains.iloc[idx+1]) if idx+1<len(g) else count
            top=count/base;bottom=next_count/base;color=COLORS[idx]
            out.append({**row.to_dict(),'scope':scope,'funnel_type':kind,'top_ratio':top,'bottom_ratio':bottom,
                'color':color,'svg':as_data_url(svg(top,bottom,color))})
    return pd.DataFrame(out)
