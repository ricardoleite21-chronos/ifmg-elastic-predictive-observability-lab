"""Ponto de entrada local do laboratório: gera, empacota dados e valida."""
import argparse,os,subprocess,sys
def run_module(module,*args):
    env=dict(os.environ);env.setdefault('OMP_NUM_THREADS','1');env.setdefault('OPENBLAS_NUM_THREADS','1');env.setdefault('MPLCONFIGDIR',os.path.join(os.getcwd(),'.generated','mpl'))
    subprocess.run([sys.executable,'-m',module,*args],check=True,env=env)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--as-of',default='2026-12-30');p.add_argument('--catalogo',default='workspace')
    a=p.parse_args()
    run_module('src.pipeline','--as-of',a.as_of)
    run_module('src.canvas');run_module('src.databricks_assets','--catalogo',a.catalogo);run_module('src.rules');run_module('src.preview')
    # Os testes de referência usam a data canônica; cenários alternativos são verificáveis com as consultas ao vivo.
    if a.as_of=='2026-12-30' and a.catalogo=='workspace':
        run_module('unittest','discover','-s','tests','-v')
    else:print('Cenário alternativo criado. Para os testes canônicos, execute python -m src.lab sem parâmetros.')
