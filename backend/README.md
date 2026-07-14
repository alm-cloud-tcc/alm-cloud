# ALM Backend - Asset and Liability Management (EFPC / Planos BD)

Backend de gestão de ativos e passivos (ALM) para Entidades Fechadas de
Previdência Complementar (EFPC), com foco em planos de **Benefício Definido (BD)**.

Principais módulos:

| Módulo | Escopo | Endpoints principais |
|--------|--------|----------------------|
| Risco de taxa de juros | Valor presente, *duration*, convexidade e sensibilidade à curva | `/interest-rate/*` |
| Sensibilidade e cenários | Sensibilidade à SELIC e cenários adversos pré-definidos | `/scenarios/*` |
| Otimização de carteiras | Otimização média-variância de Markowitz e imunização ALM | `/optimization/*` |
| Administração e relatórios | *Dashboard*, trilha de auditoria e relatório consolidado em PDF | `/dashboard/*` |
| Dados públicos - Premissas | Importação SELIC/IPCA com fallback determinístico | `/market-data/*` |

A arquitetura segue **Clean Architecture** (monólito modular):

```
alm/
├── domain/finance/     # cálculos puros (PV, duration, convexidade, Markowitz, cenários) - sem I/O
├── application/        # casos de uso (services) e mapeadores
├── infrastructure/     # adapters: banco (SQLAlchemy), segurança (JWT), relatórios (PDF), market data
└── api/                # camada de entrega FastAPI (routers + schemas Pydantic)
```

---

## 1. Pré-requisitos

- **Python 3.11+** (testado em 3.12)
- **pip** e **venv**
- Opcional: **PostgreSQL** (produção). Sem configuração, o backend usa **SQLite** local (`alm.db`).

---

## 2. Instalação

A partir da pasta `backend/`:

```bash
cd backend

# criar e ativar o ambiente virtual
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# instalar o pacote e as dependências de desenvolvimento
pip install --upgrade pip
pip install -e ".[dev]"
```

---

## 3. Executar a aplicação

```bash
# a partir de backend/, com a venv ativada
uvicorn alm.main:app --reload --port 8000
```

Na primeira execução o backend **cria o schema** e faz o **seed** de dados
iniciais (um usuário admin, uma carteira, uma massa de passivos e um conjunto
de premissas versionado).

Acesse:

- **API**: <http://localhost:8000/api/v1>
- **Documentação interativa (Swagger/OpenAPI)**: <http://localhost:8000/docs>
- **ReDoc**: <http://localhost:8000/redoc>
- **Health check**: <http://localhost:8000/api/v1/health>

### Credenciais padrão

| Campo | Valor |
|-------|-------|
| E-mail | `admin@example.com` |
| Senha | `admin123` |

> Defina `ALM_SEED_ADMIN_EMAIL` / `ALM_SEED_ADMIN_PASSWORD` e `ALM_SECRET_KEY`
> em qualquer ambiente real. **Não** use as credenciais padrão em produção.

---

## 4. Exemplo de uso (autenticação + cálculo)

```bash
# 1) obter token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin@example.com&password=admin123" \
  | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

# 2) valor presente de um fluxo sobre uma curva de juros
curl -s -X POST http://localhost:8000/api/v1/interest-rate/present-value \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"cash_flows":[{"time":1,"amount":1000}],
       "curve":{"points":[{"tenor":1,"rate":0.10}]}}'

# 3) dashboard consolidado sobre os dados semeados
curl -s -X POST http://localhost:8000/api/v1/dashboard \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"portfolio_id":1,"liability_cohort_id":1,"assumption_set_id":1}'
```

---

## 5. Configuração (variáveis de ambiente)

Todas as variáveis usam o prefixo `ALM_` e podem ser definidas no ambiente ou em
um arquivo `.env` na pasta `backend/`.

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `ALM_DATABASE_URL` | `sqlite:///./alm.db` | URL do banco (ex.: `postgresql+psycopg2://user:pass@host:5432/alm`) |
| `ALM_SECRET_KEY` | `dev-insecure-change-me` | Chave de assinatura dos tokens JWT |
| `ALM_ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | Validade do token de acesso |
| `ALM_ENVIRONMENT` | `development` | Ambiente lógico |
| `ALM_SEED_ADMIN_EMAIL` | `admin@example.com` | E-mail do usuário admin semeado |
| `ALM_SEED_ADMIN_PASSWORD` | `admin123` | Senha do usuário admin semeado |
| `ALM_CORS_ORIGINS` | `["http://localhost:4200", ...]` | Origens permitidas para CORS |
| `ALM_GOOGLE_CLIENT_ID` | `""` | Client ID OAuth do "Entrar com Google" (vazio = desabilitado) |
| `ALM_GOOGLE_DEFAULT_ROLE` | `viewer` | Papel atribuído a novos usuários do Google |
| `ALM_GOOGLE_ALLOWED_DOMAIN` | `""` | Restringe o login Google a um domínio (vazio = qualquer conta) |
| `ALM_BRAPI_TOKEN` | `""` | Token brapi.dev para dados de ações da B3 (recomendado; evita rate limit) |
| `ALM_TESOURO_DATASET_ID` | *(UUID oficial)* | ID do dataset CKAN do Tesouro (descoberta automática do CSV) |
| `ALM_TESOURO_CKAN_BASE_URL` | *(Tesouro Transparente)* | Base da API CKAN usada para descobrir o CSV |
| `ALM_TESOURO_CSV_URL` | `""` | Override opcional: fixa a URL do CSV e pula a descoberta automática |
| `ALM_MARKET_HTTP_TIMEOUT` | `12.0` | Timeout (s) das chamadas às fontes de mercado |

> **Dados de mercado ao vivo (sem fallback offline).** Os ativos são reais e
> buscados em tempo de execução: **Tesouro Direto** (CSV público), **ações da B3**
> via **brapi.dev** e **SELIC/IPCA** via **Bacen SGS**. Se uma fonte estiver
> indisponível, a API responde **HTTP 502** (não há dados sintéticos). Para as
> ações da B3, defina `ALM_BRAPI_TOKEN` (token gratuito em brapi.dev) para evitar
> limites de requisição - Tesouro e Bacen não exigem token.

Exemplo de `.env` (veja também `backend/.env.example`):

```env
ALM_DATABASE_URL=postgresql+psycopg2://alm:alm@localhost:5432/alm
ALM_SECRET_KEY=troque-esta-chave
ALM_ACCESS_TOKEN_EXPIRE_MINUTES=15
ALM_BRAPI_TOKEN=seu-token-brapi
ALM_GOOGLE_CLIENT_ID=seu-client-id.apps.googleusercontent.com
```

---

## 6. Banco de dados e migrações (Alembic)

Em produção o schema é gerido por **migrações versionadas** (não por `create_all`).

```bash
# aplicar todas as migrações
alembic upgrade head

# reverter para o estado inicial (rollback)
alembic downgrade base

# gerar uma nova migração após alterar os modelos
alembic revision --autogenerate -m "descricao da mudanca"
```

O Alembic usa a mesma `ALM_DATABASE_URL` da aplicação.

---

## 7. Testes e cobertura

A suíte cobre a **correção numérica** (comparação com cálculos de referência
independentes) e a **integridade automatizada** (cobertura declarada nos
módulos de cálculo).

```bash
# rodar toda a suíte com relatório de cobertura
pytest --cov=alm --cov-report=term-missing

# somente os testes de correção numérica
pytest -m numerical

# somente os testes de integração (API ponta a ponta)
pytest -m integration
```

Resultado esperado: **todos os testes passando**, com cobertura agregada em
torno de 90%+ e cobertura ≥ 88% nos módulos de cálculo (`alm/domain/finance/`).

---

## 8. Qualidade de código

```bash
ruff check alm tests      # lint
black alm tests           # formatação
```

---

## 9. Reprodutibilidade

Para reconstruir o ambiente e reexecutar os cálculos a partir do repositório
limpo:

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest -m numerical          # reproduz a bateria de correção numérica
uvicorn alm.main:app         # sobe a API com dados iniciais semeados
```

Os cálculos são determinísticos (fluxos ordenados/agregados, *seed* fixo no
adaptador de *market data* offline), de modo que os resultados numéricos são
reproduzíveis entre execuções e ambientes.

---

## 10. Principais endpoints

Base: `http://localhost:8000/api/v1`

| Método | Rota | Descrição |
|--------|------|-----------|
| `POST` | `/auth/login` | Autenticação e-mail/senha (retorna JWT) |
| `POST` | `/auth/google` | Login com Google (verifica ID token; provisiona usuário) |
| `GET`  | `/auth/config` | Configuração pública (se o login Google está habilitado) |
| `GET`  | `/auth/me` | Usuário autenticado |
| `POST` | `/interest-rate/present-value` | Valor presente na curva |
| `POST` | `/interest-rate/duration` | *Duration* e convexidade |
| `POST` | `/interest-rate/balance-metrics` | Métricas do balanço (ativo × passivo) |
| `POST` | `/interest-rate/balance-metrics/persisted` | Métricas do balanço usando dados persistidos |
| `POST` | `/interest-rate/sensitivity` | Sensibilidade a deslocamentos paralelos |
| `POST` | `/interest-rate/sensitivity/persisted` | Sensibilidade paralela usando dados persistidos |
| `POST` | `/interest-rate/sensitivity/nonparallel` | Deslocamentos não paralelos |
| `POST` | `/interest-rate/sensitivity/nonparallel/persisted` | Deslocamentos não paralelos usando dados persistidos |
| `POST` | `/scenarios/selic` | Sensibilidade à SELIC |
| `POST` | `/scenarios/selic/persisted` | Sensibilidade à SELIC usando dados persistidos |
| `POST` | `/scenarios/adverse` | Cenários adversos pré-definidos |
| `POST` | `/scenarios/adverse/persisted` | Cenários adversos usando dados persistidos |
| `POST` | `/optimization/markowitz` | Otimização média-variância |
| `POST` | `/optimization/markowitz/portfolio` | Otimização da parcela de ações B3 (retornos reais, via brapi) |
| `POST` | `/market-data/assumptions` | Importa premissas SELIC/IPCA ao vivo do Bacen (sem fallback) |
| `GET`  | `/market-data/securities/tesouro` | Lista títulos do Tesouro Direto (ao vivo) |
| `GET`  | `/market-data/securities/b3` | Busca ações da B3 por ticker/nome (ao vivo, brapi) |
| `GET/POST` | `/portfolios`, `/liabilities`, `/assumptions` | Catálogo (ativos reais, passivos, premissas versionadas) |
| `POST` | `/dashboard` | *Dashboard* consolidado |
| `GET`  | `/dashboard/runs` | Trilha de auditoria das execuções |
| `GET`  | `/dashboard/audit-summary` | Sumário da trilha de auditoria |
| `GET`  | `/health`, `/ready` | *Health/readiness checks* |

A especificação **OpenAPI** completa está disponível em `/docs` e `/openapi.json`.

---

## 11. Solução de problemas

- **`ModuleNotFoundError: alm`** - ative a venv e rode `pip install -e ".[dev]"`
  a partir de `backend/`.
- **Porta 8000 ocupada** - use `--port <outra>`.
- **Erro de conexão com PostgreSQL** - confira `ALM_DATABASE_URL` e se o serviço
  está ativo; sem essa variável o backend usa SQLite automaticamente.
- **Token expirado (401)** - refaça o login; o padrão de validade é 15 minutos.
