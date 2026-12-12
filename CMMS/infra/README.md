# Deploy do CMMS na Azure

Um único **Web App Linux** (App Service) serve a API, o MCP e o frontend
compilado na mesma origem — por isso não há CORS a configurar. O banco é
**SQLite** em `/home/data/cmms.sqlite3`, disco persistente do App Service.
Configuração propositalmente permissiva, para uso educacional.

Pré-requisitos no computador: **Azure CLI** logado (`az login`), **Python 3.12+**,
**uv** e **Node.js 20+**. Os scripts são Python puro: funcionam igual no Mac e no
Windows. Rode tudo na pasta `CMMS`.

## 1. Provisionar (primeira vez)

```bash
python3 infra/provisionar.py     # macOS/Linux
py infra\provisionar.py          # Windows
```

O que ele faz:

1. confere a sessão do `az` e mostra a assinatura em uso;
2. cria o Resource Group;
3. tenta **região × plano** até um funcionar — padrão `B1` e depois `F1`, em
   `brazilsouth, eastus2, eastus, centralus, …`. Falta de cota, política de
   região, plano indisponível ou chamada travada (tempo limite) → próxima
   combinação. Planos vazios de tentativas falhas são removidos;
4. cria o Web App (Python 3.13; cai para 3.12 se a região não tiver);
5. grava as App Settings (SQLite, CORS liberado, admin inicial) e o comando de
   inicialização;
6. empacota backend + frontend e publica; espera `/api/v1/health` responder.

No fim imprime a **URL**, o **login/senha do administrador** e o **nome do Web
App**. Tudo fica salvo em `.azure/cmms-azure.json` (fora do git). Rodar de novo
reaproveita o que já existe.

Opções:

```bash
python3 infra/provisionar.py --skus F1             # só o plano gratuito
python3 infra/provisionar.py --regioes eastus2,westus2
python3 infra/provisionar.py --admin-email prof@escola.br
python3 infra/provisionar.py --sem-deploy          # só a infraestrutura
```

**B1 ou F1?** `B1` (~US$ 13/mês) fica sempre ligado: o worker MQTT e o detector
em background funcionam a aula toda. `F1` é grátis, mas dorme após ~20 min sem
acesso e tem 60 min de CPU por dia — o worker para junto.

## 2. Publicar alterações

```bash
python3 infra/deploy.py          # macOS/Linux
py infra\deploy.py               # Windows
```

Usa o Web App registrado em `.azure/cmms-azure.json`. Em outra máquina:
`python3 infra/deploy.py --grupo cmms-rg-xxxx --app cmms-xxxx`.

## 3. Pipeline no Azure DevOps

1. Em **Project settings › Service connections › New › Azure Resource Manager**,
   crie uma conexão com a mesma assinatura chamada `cmms-azure`.
2. Em `azure-pipelines.yml`, troque `webAppName` pelo nome impresso no passo 1.
3. Crie a pipeline apontando para `azure-pipelines.yml` (funciona com o CMMS na
   raiz do repositório ou em `CMMS/`). Na primeira execução, clique **Permit**.

Etapas: lint + testes do backend e do frontend → pacote (o mesmo
`infra/deploy.py --somente-pacote`) → deploy em `main`/`master` → conferência de
saúde. Nenhum segredo passa pela pipeline.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| "Sem cota de App Service nas regiões tentadas" | Peça cota em <https://aka.ms/azure-quota> (Provider *App Service*) ou tente `--regioes` diferentes. Assinaturas de estudante costumam liberar só algumas regiões. |
| A aplicação não responde depois do deploy | `az webapp log tail -g <grupo> -n <app>`. O primeiro start instala as dependências e pode levar até ~10 min no F1. |
| Esqueci a senha do admin | Está em `.azure/cmms-azure.json`. |
| Apagar tudo | `az group delete -n <grupo> --yes --no-wait` |

O worker MQTT roda dentro do processo web: mantenha **uma instância**.
