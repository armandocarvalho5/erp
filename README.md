# ERP

Sistema de gestão (estilo Conta Azul) para uso próprio, com várias empresas e perfis de acesso.

## Stack
- Python 3.13 + Django 5.2
- PostgreSQL 16
- Templates Django + Bootstrap (HTMX pode ser adicionado nos módulos)
- Docker Compose para execução

## Rodando com Docker
```bash
cp .env.example .env
docker compose up --build
```
Acesse http://localhost:8000, crie uma conta e depois cadastre sua empresa.

## Rodando localmente (SQLite)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

## Testes
```bash
python manage.py test
```

## Estrutura
- `config/`: configurações do projeto
- `core/`: empresas, vínculos (membros), perfis e permissões
  - `permissoes.py`: matriz perfil x módulo
  - `models.py`: `Empresa`, `Membro` e a base `ModeloDaEmpresa` (todos os dados de negócio herdam dela)
  - `middleware.py`: define a empresa ativa de cada requisição

## Próximos módulos
1. `cadastros`: clientes, fornecedores, produtos e serviços
2. `financeiro`: contas a pagar e receber, lançamentos, fluxo de caixa
3. `vendas`: orçamentos e pedidos
4. `conciliacao`: importação de OFX/CSV
5. `relatorios`: DRE e KPIs
6. `estoque`
