# Nexora Analytics API

Backend Flask para análise de campanhas e publicações de marketing. A organização acompanha o Marketplace-System: `routes.py` registra endpoints, controllers tratam HTTP, services concentram regras e `Infrastructure/Model` contém os models SQLAlchemy. O banco padrão é SQLite, armazenado localmente; não é necessário instalar ou iniciar um servidor MySQL.

Os dados gerados pelo seed são sintéticos e não representam o Citi Bank nem qualquer cliente real. A análise atual é descritiva: recomendações mostram padrões observados, não provam que um conteúdo causou uma conversão.

## Arquitetura

```mermaid
flowchart LR
    Client[React ou cliente REST] --> Routes[Flask routes.py]
    Routes --> Auth[JWT e Controllers]
    Auth --> Services[Services]
    Services --> Models[SQLAlchemy Models]
    Services --> Pandas[Pandas: indicadores e recomendações]
    Models --> SQLite[(SQLite: instance/nexora.db)]
    Pandas --> Routes
```

Fluxo: o cliente envia JSON e um JWT; a rota valida a autenticação e delega ao controller; o controller chama o service; o service consulta ou atualiza os models; os resultados agregados voltam como JSON ou CSV.

## Estrutura

```text
.
|-- run.py
|-- requirements.txt
|-- scripts/
|   |-- init_db.py
|   `-- seed_data.py
|-- src/
|   |-- routes.py
|   |-- config/data_base.py
|   |-- Application/
|   |   |-- Controllers/
|   |   `-- Service/
|   `-- Infrastructure/Model/
`-- tests/test_api.py
```

- `src/routes.py`: cria a aplicação, configura CORS/JWT e registra endpoints.
- `src/Application/Controllers`: traduz HTTP para chamadas de serviço e respostas JSON.
- `src/Application/Service`: valida dados, aplica regras de negócio e calcula análises.
- `src/Infrastructure/Model`: models e relacionamentos para usuários, campanhas, publicações, métricas e conversões.
- `scripts`: cria as tabelas e insere a base simulada.
- `tests`: fluxo automatizado de autenticação, publicação, métricas e funil.

O relacionamento principal é `usuario 1:N campanha 1:N publicacao 1:1 metricas` e `publicacao 1:1 conversoes`. Cada publicação guarda o total mais recente de métricas e conversões, não snapshots históricos. O gráfico mensal agrupa esses totais pelo mês de publicação; evolução temporal das métricas exigiria uma tabela de snapshots em uma etapa posterior.

## Executar no Windows

Requer Python 3.10+. O SQLite é incluído com Python; não requer instalação ou configuração de serviço de banco de dados.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

O arquivo `.env` é opcional. Configure nele `DATABASE_URL=sqlite:///nexora.db` para usar `instance/nexora.db` (padrão) ou informe outra URL compatível com SQLAlchemy. Defina `SECRET_KEY` e `JWT_SECRET_KEY` para manter chaves estáveis entre reinicializações; se omitidas, são geradas aleatoriamente a cada execução. O arquivo do banco em `instance/` é local e ignorado pelo Git. As tabelas ausentes são criadas sem apagar ou recriar as existentes; alterações futuras de schema exigem migrações.

### Acessar a demonstração pelo celular

O QR code deve abrir a URL do **frontend**, não a API Flask. Na demonstração local, conecte o celular e o computador à mesma rede Wi-Fi, inicie o servidor do frontend aceitando conexões da rede (por exemplo, Vite com `--host 0.0.0.0`) e gere o QR a partir da URL local do frontend, como `http://192.168.1.25:5173`. Configure `VITE_API_URL` no frontend para `http://192.168.1.25:5000/api`, substituindo o IP pelo endereço IPv4 do computador. O backend já escuta em todas as interfaces; configure `CORS_ORIGINS` no `.env` com a origem exata do frontend, por exemplo `http://localhost:5173,http://192.168.1.25:5173`, e reinicie-o. Libere as portas do frontend e `5000` no firewall da rede privada, se necessário.

Para uma demonstração pública, publique o frontend e a API em endereços acessíveis pela internet; configure `VITE_API_URL` para a URL HTTPS da API e inclua a origem HTTPS do frontend em `CORS_ORIGINS` no backend publicado. O QR deve apontar para a URL HTTPS pública do frontend. Não use endereços `localhost` no QR nem na configuração do celular: eles apontam para o próprio telefone. A pasta do frontend é separada deste repositório, então a geração/visualização do QR e a configuração do servidor Vite precisam ser implementadas nela.

Para criar e carregar os dados sintéticos, defina uma senha de demonstração sem gravá-la no código ou em arquivos versionados:

```powershell
$env:DEMO_PASSWORD = Read-Host "Senha da conta de demonstração"
python -m scripts.init_db
python -m scripts.seed_data
python run.py
```

A criação das tabelas também ocorre automaticamente quando a aplicação inicia, então os scripts de inicialização são opcionais. Cada nova conta recebe uma base sintética própria (6 campanhas e 120 publicações com métricas e conversões), marcada como simulada e vinculada somente ao seu usuário. Os dados ficam no SQLite e permanecem disponíveis após reiniciar o backend. Para preencher contas antigas que ainda não tenham campanhas, execute `python -m scripts.seed_existing_users`; o script preserva contas com campanhas existentes e pode ser repetido com segurança. A carga do seed da conta demo também é idempotente. Para um banco novo, `DEMO_PASSWORD` é obrigatório; `DEMO_EMAIL` é opcional e usa `demo@nexora.local` como padrão. A API ficará em `http://localhost:5000`; verifique `GET /api/health`.

Para voltar ao MySQL futuramente, configure `DATABASE_URL` com uma URI `mysql+pymysql://...` e instale o driver opcional com `python -m pip install PyMySQL`; o servidor MySQL só será necessário nessa configuração.

Para rodar os testes automatizados:

```powershell
python -m unittest discover -s tests -v
```

## Endpoints

| Método | Endpoint | Acesso | Uso |
|---|---|---|---|
| `GET` | `/api/health` | Público | Saúde da API |
| `POST` | `/api/auth/register` | Público | Cria usuário analista |
| `POST` | `/api/auth/login` | Público | Retorna JWT |
| `GET` | `/api/auth/me` | JWT | Usuário autenticado |
| `GET`, `POST` | `/api/campaigns` | JWT | Lista ou cria campanhas |
| `GET`, `PUT`, `DELETE` | `/api/campaigns/{id}` | JWT | Consulta, edita ou remove campanha própria |
| `GET`, `POST` | `/api/campaigns/{id}/publications` | JWT | Lista ou cria publicação |
| `PUT`, `DELETE` | `/api/publications/{id}` | JWT | Edita ou remove publicação própria |
| `PUT` | `/api/publications/{id}/metrics` | JWT | Atualiza views, likes, comments, shares e clicks |
| `PUT` | `/api/publications/{id}/conversions` | JWT | Atualiza downloads, signups e active_users |
| `GET` | `/api/publications` | JWT | Lista; aceita `format`, `theme`, `start_date` e `end_date` |
| `GET` | `/api/dashboard` | JWT | Totais e série mensal |
| `GET` | `/api/analysis/conversion` | JWT | Funil e taxas entre etapas |
| `GET` | `/api/analysis/breakdown?by=campaign` | JWT | Compara campanha, formato ou tema (`by=campaign`, `format` ou `theme`) |
| `GET` | `/api/recommendations` | JWT | Comparações descritivas com evidências |
| `GET` | `/api/reports/publications.csv` | JWT | Exporta dados filtrados em CSV |
| `POST` | `/api/assistant/chat` | JWT | Explica indicadores em linguagem simples com contexto agregado da conta |

O assistente usa a API Google Gemini. Configure `GEMINI_API_KEY` somente no ambiente ou `.env` do backend (nunca no frontend nem em arquivos versionados); `GEMINI_MODEL` permite trocar o modelo e usa `gemini-2.5-flash` por padrão. Sem a chave, o endpoint retorna `503 assistant_not_configured`. O pedido deve conter `{"message":"..."}` (até 2.000 caracteres) e a resposta contém `{"answer":"..."}`. Para responder perguntas sobre desempenho, o backend envia ao Gemini totais e agrupamentos agregados da conta autenticada (campanhas, formatos e temas; até 20 grupos por categoria), além da pergunta. Não envia senha, JWT, nem títulos ou textos das publicações. O endpoint não altera os dados.

Exemplo de chamada autenticada:

```powershell
Invoke-RestMethod -Method Post http://localhost:5000/api/assistant/chat `
  -Headers @{ Authorization = "Bearer $($login.access_token)" } `
  -ContentType 'application/json' `
  -Body '{"message":"Explique meus resultados em linguagem simples"}'
```

Exemplo de login e chamada autenticada:

```powershell
$demoEmail = if ($env:DEMO_EMAIL) { $env:DEMO_EMAIL } else { 'demo@nexora.local' }
$login = Invoke-RestMethod -Method Post http://localhost:5000/api/auth/login `
  -ContentType 'application/json' `
  -Body (@{ email = $demoEmail; password = $env:DEMO_PASSWORD } | ConvertTo-Json)
Invoke-RestMethod http://localhost:5000/api/dashboard `
  -Headers @{ Authorization = "Bearer $($login.access_token)" }
```

Formatos aceitos para publicações: `reels`, `carousel` e `image`. Datas de campanha usam `AAAA-MM-DD`; `published_at` usa ISO 8601. Métricas aceitam apenas inteiros não negativos.

## Análise e próximos passos

Pandas calcula os totais, taxas do funil e comparações por formato/tema. Uma recomendação só é emitida quando há pelo menos três publicações no grupo e dados de visualizações; sem amostra suficiente a API informa `insufficient_data`. Scikit-learn está listado para a etapa de modelagem, mas nenhum modelo preditivo é treinado neste MVP: dados sintéticos e poucas observações não sustentam uma previsão acadêmica confiável.

Antes de produção, acrescente migrações de schema, limitação de tentativas de login, política de rotação de chaves, validação formal dos payloads e histórico de snapshots. Não use dados pessoais ou dados internos do banco sem autorização e base legal apropriada.