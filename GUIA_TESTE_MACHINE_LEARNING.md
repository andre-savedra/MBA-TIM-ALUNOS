# Guia rápido · Machine Learning no CMMS

## 0. Preparar (uma vez)

```sh
cd CMMS/backend
uv run python manage.py migrate        # cria as tabelas do detector
uv run python manage.py runserver 127.0.0.1:8000
```

Em outro terminal: `cd CMMS/frontend && npm run dev` → abra http://localhost:5173.

## 1. Gráfico das variáveis internas

**Dados de produção** → clique no ativo → campo **Variável**.
As variáveis de dentro do JSON aparecem no grupo **data[ ] › data** (`surfaceTemperature`, `velX`…). Dá para buscar pelo nome.

## 2. Treinar um detector

1. Em Dados de produção, clique **Machine Learning**.
2. **Passo 1 · Dados:** escolha **Histórico do CMMS** → *Carregar histórico*, ou **Importar JSON** → selecione `medicoes-exemplo-com-falhas.json` (na raiz do repositório; tem 2 falhas simuladas).
3. **Passo 2 · Variáveis:** deixe marcadas `surfaceTemperature`, `velX`, `velY`, `velZ`.
   Escolha **Marcar intervalo** e clique no **início** e no **fim** do primeiro pico. Aparecem triângulos vermelhos.
4. **Passo 3:** clique **Treinar modelo**.

Esperado com o arquivo de exemplo: *falhas marcadas detectadas* = todas, *ordens que o histórico teria aberto* = 2. O segundo pico conta como "falso alarme" porque você não o marcou — o modelo achou sozinho uma falha não rotulada. Bom ponto para discutir com a turma.

## 3a. Rodar no CMMS (background)

1. **Passo 4** → **Background no CMMS** → *Ativar no CMMS*.
2. Provoque a falha: no Swagger do simulador, faça **3 vezes seguidas, em menos de 30 s**, `POST /__sim/measurements`:
   ```json
   {"sensorId":"0cdf340984cbae93dcc4d193","data":{"surfaceTemperature":90}}
   ```
   Rápido porque o simulador gera uma leitura normal por minuto, e uma leitura normal no meio zera a sequência.
3. Clique *Coletar todos agora* no Node-RED (ou aguarde o ciclo).
4. Em segundos, a tabela **Ordens abertas pelo detector** mostra a OM. Ela também aparece nos Dashboards.

## 3b. Rodar no edge (app no computador)

1. **Passo 4** → **Edge computing** → confira o **endereço do Mosquitto local** (`mqtt://127.0.0.1:1883`) e o **tópico** → escolha **Windows** ou **Mac** → *Baixar app edge*.
2. Descompacte o `.zip` e dê **dois cliques** em `CMMS-Edge-Detector`.
3. Só na primeira vez:
   - **Windows:** "O Windows protegeu o computador" → *Mais informações* → *Executar assim mesmo*.
   - **Mac:** se for bloqueado, abra *Ajustes do Sistema › Privacidade e Segurança* → *Abrir mesmo assim*.
4. O navegador abre o painel (http://127.0.0.1:8765). Espere os cartões **CMMS**, **Mosquitto local** e **Recebendo dados** ficarem verdes.
5. Provoque a falha como no item 3a. O painel mostra **Anomalia detectada** e o número da OM aberta.

**Sem Mosquitto local?** No painel do edge, em *Configuração*, use o broker da Azure: `ws://IP-DA-VM:80/mqtt`, com usuário e senha do broker → *Salvar e reconectar*.

## 4. O que conferir na ordem

- Prioridade **Alta**, criada por **Detector de anomalias (IA)**.
- A descrição diz o modelo, o score, o limiar e as variáveis que mais se afastaram do normal.
- Nova detecção com a OM ainda aberta **não duplica**: vira uma anotação na mesma ordem.

## Se algo não funcionar

| Sintoma | Verifique |
|---|---|
| Erro ao abrir Machine Learning | Rodou o `migrate` do passo 0? |
| Treino recusado | Precisa de 20 leituras normais. Amplie o período ou importe o JSON. |
| Aviso "falhas não se distinguem" | As leituras marcadas parecem normais nessas variáveis. Marque o pico certo ou troque as variáveis. |
| Background não abre OM | O modelo está "Background no CMMS"? O broker MQTT do CMMS está conectado? Foram 3 leituras seguidas acima do limiar? |
| Edge: CMMS vermelho | O backend precisa estar rodando no mesmo computador (`127.0.0.1:8000`). Baixar o pacote de novo gera uma chave nova. |
| Edge: Mosquitto vermelho | O endereço e o tópico estão certos? O Mosquitto local está rodando? |
| Edge: "Modelo inativo" | No CMMS, o modelo foi trocado para outro modo. Baixe o pacote de novo. |
