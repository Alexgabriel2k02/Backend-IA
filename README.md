# Nexora Analytics API

Backend Flask para análise de campanhas e publicações de marketing. A organização acompanha o Marketplace-System: `routes.py` registra endpoints, controllers tratam HTTP, services concentram regras e `Infrastructure/Model` contém os models SQLAlchemy. O banco padrão é SQLite, armazenado localmente; não é necessário instalar ou iniciar um servidor MySQL.

As campanhas e publicações de seed são demonstrativas e não representam o Citi Bank nem qualquer cliente real. O seed não gera métricas ou conversões: só dados observados/manual ou já existentes podem preencher esses campos. A análise é descritiva; padrões observados não provam que um conteúdo causou uma conversão.

O Laboratório de conteúdo compara métricas por publicação, tema, formato e termos de legenda; as taxas sem denominador válido são `null`. Alcance é usado como exposição quando disponível, com visualizações como alternativa. Tendências reais do Google Trends são consultadas via SerpAPI, sem fallback fictício; o índice é relativo e não representa volume absoluto. A sincronização da Graph API do Instagram atualiza somente métricas retornadas para a mídia. A API não fornece cliques no link, instalações, cadastros nem usuários ativos por publicação; esses dados precisam vir de instrumentação ou registro manual e ser identificados como demonstrativos quando sintéticos. Experimentos de legenda começam sem resultados; o analista registra os dados observados. Não há distribuição automática de audiência nem publicação de variantes. Rascunhos usam templates locais quando `GEMINI_API_KEY` não está configurada; com a variável definida, somente tema, formato e etapa são enviados ao Gemini para gerar três opções.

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

O relacionamento principal é `usuario 1:N campanha 1:N publicacao 1:1 metricas` e `publicacao 1:1 conversoes`; experimentos de legenda também são vinculados ao usuário e têm duas variantes persistidas. Cada publicação guarda o total mais recente de métricas e conversões, não snapshots históricos. O schema adiciona colunas de forma compatível com tabelas existentes; `reach_available` diferencia alcance não informado de alcance observado igual a zero. A inicialização atualiza apenas a legenda placeholder conhecida em publicações de campanhas marcadas como simuladas; legendas próprias e métricas não são alteradas. O gráfico mensal agrupa os totais pelo mês de publicação; evolução temporal exigiria snapshots.

## Executar no Windows

Requer Python 3.10+. O SQLite é incluído com Python; não requer instalação ou configuração de serviço de banco de dados.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

O arquivo `.env` é opcional. Configure nele `DATABASE_URL=sqlite:///nexora.db` para usar `instance/nexora.db` (padrão) ou informe outra URL compatível com SQLAlchemy. Defina `SECRET_KEY` e `JWT_SECRET_KEY` como valores fortes e estáveis; são obrigatórias com `APP_ENV=production` e nunca devem ser enviadas ao frontend. As chaves opcionais `GEMINI_API_KEY`, `SERPAPI_API_KEY` e `INSTAGRAM_ACCESS_TOKEN` também ficam somente no backend. `GEMINI_MODEL` e `INSTAGRAM_GRAPH_VERSION` selecionam versões dos provedores; `CORS_ORIGINS` contém origens do frontend, separadas por vírgula. O arquivo do banco em `instance/` é local e ignorado pelo Git. As tabelas ausentes são criadas sem apagar as existentes e colunas novas são adicionadas durante a inicialização.

### Acessar a demonstração pelo celular

O QR code deve abrir a URL do **frontend**, não a API Flask. Na demonstração local, conecte o celular e o computador à mesma rede Wi-Fi, inicie o servidor do frontend aceitando conexões da rede (por exemplo, Vite com `--host 0.0.0.0`) e gere o QR a partir da URL local do frontend, como `http://192.168.1.6:5173`. Configure `VITE_API_URL` no frontend para `http://192.168.1.6:5000/api`, substituindo o IP pelo endereço IPv4 atual do computador. No `.env` local do backend, `CORS_ORIGINS` deve conter a origem exata do frontend (protocolo, IP e porta, sem caminho), separada por vírgulas. Se o IP mudar, atualize essa variável no `.env` e reinicie o backend para recarregá-la. Libere as portas do frontend e `5000` no firewall da rede privada, se necessário.

Para uma demonstração pública, publique o frontend e a API em endereços acessíveis pela internet; configure `VITE_API_URL` para a URL HTTPS da API e inclua a origem HTTPS do frontend em `CORS_ORIGINS` no backend publicado. O QR deve apontar para a URL HTTPS pública do frontend. Não use endereços `localhost` no QR nem na configuração do celular: eles apontam para o próprio telefone. A pasta do frontend é separada deste repositório, então a geração/visualização do QR e a configuração do servidor Vite precisam ser implementadas nela.

### Publicar para acesso fora da rede local (Render + Vercel)

O arquivo `render.yaml` prepara uma API Gunicorn e um PostgreSQL no Render. Importe este repositório no Render como Blueprint; após criar o serviço, configure `CORS_ORIGINS` com a origem HTTPS exata do frontend Vercel (sem caminho final). No projeto Vercel `Alexgabriel2k02/Frontend-IA-2`, defina `VITE_API_URL` como `https://<URL-DO-SERVIÇO-RENDER>/api` para Preview e Production, então publique/republique o frontend. O QR deve apontar para o endereço HTTPS público do Vercel. `SECRET_KEY` e `JWT_SECRET_KEY` são geradas pelo Blueprint; não as coloque no frontend.

Esta configuração usa planos gratuitos apenas para demonstração: serviços web gratuitos do Render podem dormir quando ociosos, e o PostgreSQL gratuito expira após 30 dias, com risco de exclusão posterior. O Render informa que planos gratuitos não são para produção. Por isso, o PostgreSQL remoto começa vazio e **não recebe os dados nem os e-mails do SQLite local**. Contas novas e suas bases fictícias são gravadas nesse PostgreSQL e duram somente enquanto ele existir. Exporte/baixe um backup antes do vencimento ou migre para um plano persistente e com backups antes de usar dados reais. Consulte as [limitações gratuitas do Render](https://render.com/docs/free).

Para criar e carregar os dados sintéticos, defina uma senha de demonstração sem gravá-la no código ou em arquivos versionados:

```powershell
$env:DEMO_PASSWORD = Read-Host "Senha da conta de demonstração"
python -m scripts.init_db
python -m scripts.seed_data
python run.py
```

A criação das tabelas também ocorre automaticamente quando a aplicação inicia. Com `SEED_SAMPLE_DATA_ON_REGISTER` habilitado, cada nova conta recebe seis campanhas e 120 publicações demonstrativas, privadas e marcadas como simuladas. Para tornar o Laboratório e o dashboard utilizáveis na demonstração, essas publicações recebem métricas e conversões sintéticas, determinísticas e claramente identificadas como demonstrativas; a inicialização preenche dados faltantes de campanhas simuladas antigas sem sobrescrever métricas já existentes. Esses valores não são dados do Instagram nem do app, não devem ser usados como resultados reais e não entram nas recomendações que consideram apenas registros não demonstrativos. Para preencher contas antigas que ainda não tenham campanhas, execute `python -m scripts.seed_existing_users`; a carga é idempotente e preserva campanhas existentes. Para um banco novo, `DEMO_PASSWORD` é obrigatório; `DEMO_EMAIL` é opcional e usa `demo@nexora.local` como padrão. A API ficará em `http://localhost:5000`; verifique `GET /api/health`.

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
| `PUT` | `/api/publications/{id}/metrics` | JWT | Atualiza views, reach, likes, comments, shares e clicks |
| `PUT` | `/api/publications/{id}/conversions` | JWT | Atualiza downloads, signups e active_users |
| `GET` | `/api/publications` | JWT | Lista; aceita `format`, `theme`, `start_date` e `end_date` |
| `GET` | `/api/dashboard` | JWT | Totais, série mensal e contagens `data_sources` de publicações demonstrativas, registradas e ainda não medidas |
| `GET` | `/api/analysis/conversion` | JWT | Funil; alcance é exposição preferencial e taxa sem denominador válido é `null` |
| `GET` | `/api/analysis/breakdown?by=campaign` | JWT | Compara campanha, formato ou tema (`by=campaign`, `format` ou `theme`), taxas e origem dos registros |
| `GET` | `/api/recommendations` | JWT | Comparações descritivas baseadas somente em campanhas não demonstrativas com dados registrados |
| `GET` | `/api/reports/publications.csv` | JWT | Exporta dados filtrados em CSV |
| `POST` | `/api/assistant/chat` | JWT | Explica indicadores em linguagem simples com contexto agregado da conta |
| `GET` | `/api/analysis/content` | JWT | Padrões descritivos por post, tema, formato e termos de legenda |
| `GET` | `/api/analysis/topic-trends` | JWT | Tendências relativas do Google Trends via SerpAPI |
| `GET`, `POST` | `/api/content/experiments` | JWT | Lista ou cria um experimento de legendas sem métricas inventadas |
| `PUT` | `/api/content/experiments/<id>/results` | JWT | Registra os totais observados por versão |
| `POST` | `/api/content/variations` | JWT | Gera três rascunhos por tema, formato e etapa da jornada |
| `POST` | `/api/publications/<id>/instagram-sync` | JWT | Sincroniza somente métricas retornadas para uma mídia mapeada não demonstrativa |

O assistente usa a API Google Gemini. Configure `GEMINI_API_KEY` somente no ambiente ou `.env` do backend (nunca no frontend nem em arquivos versionados); `GEMINI_MODEL` permite trocar o modelo e usa `gemini-2.5-flash` por padrão. Sem a chave, o endpoint retorna `503 assistant_not_configured`. O pedido deve conter `{"message":"..."}` (até 2.000 caracteres) e a resposta contém `{"answer":"..."}`. Para responder perguntas sobre desempenho, o backend envia ao Gemini totais e agrupamentos agregados da conta autenticada (campanhas, formatos e temas; até 20 grupos por categoria), além da pergunta. Não envia senha, JWT, nem títulos ou textos das publicações. O endpoint não altera os dados.

Para tendências, configure `SERPAPI_API_KEY` somente no ambiente do backend. A API consulta temas financeiros no Google Trends para o Brasil e não usa dados simulados como fallback; sem a chave retorna `503 trends_not_configured` e falhas do provedor retornam erro. O índice é relativo à janela de 12 meses e às consultas comparadas, não é volume absoluto de pesquisa.

Para sincronização de métricas do Instagram, configure `INSTAGRAM_ACCESS_TOKEN` e, se necessário, ajuste `INSTAGRAM_GRAPH_VERSION`. O conector usa `graph.facebook.com` (login via Facebook), requer uma conta profissional e permissões como `instagram_basic` e `instagram_manage_insights` (e `pages_read_engagement`, conforme a conta). Informe o ID de mídia retornado pela Graph API em uma publicação real. O token vai no cabeçalho da chamada servidor-servidor, nunca na resposta. A sincronização não processa campanhas demonstrativas e atualiza apenas valores efetivamente retornados. A Graph API não atribui cliques no link, instalações, cadastros ou usuários ativos a cada publicação; use o registro autenticado para informar valores vindos de uma fonte autorizada. A taxa de usuários ativos é apenas descritiva sem instrumentação de eventos do app. Os experimentos não randomizam nem distribuem audiência automaticamente: compare as versões na plataforma de publicação e registre os totais observados.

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