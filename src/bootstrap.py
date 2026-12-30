"""Gera segredos exclusivos para o laboratório local, sem imprimir senhas."""
import secrets,os
from pathlib import Path
def create(path=Path('.env')):
    if path.exists():
        print('.env já existe; nenhum segredo alterado.');return False
    values={'STACK_VERSION':'9.6.0',**{k:secrets.token_hex(24) for k in ['ELASTIC_PASSWORD','KIBANA_PASSWORD','KIBANA_ENCRYPTION_KEY','KIBANA_SESSION_KEY','KIBANA_REPORTING_KEY']}}
    with path.open('x',encoding='utf-8') as f:
        f.write('\n'.join(f'{k}={v}' for k,v in values.items())+'\n')
    try: os.chmod(path,0o600)
    except OSError: pass
    print('Arquivo .env criado. Use a senha ELASTIC_PASSWORD no Kibana (usuário elastic).');return True
if __name__=='__main__':create()
