# aws/: come gira Responsa in produzione

Tutto sta in `eu-central-1`.

## L'architettura

- **CloudFront** risponde su `responsarsm.com` (DNS su Route 53). Serve il
  frontend da un bucket S3 e inoltra le API, attraverso una VPC origin, a un
  load balancer **interno**: il backend non ha un indirizzo pubblico.
- **Il backend** è un task Fargate (0,25 vCPU, 1 GB) del servizio ECS
  `graphresponsa-api`, nel cluster `graphresponsa-cluster`, con l'immagine del
  repository ECR `graphresponsa`.
- **Neo4j** Community gira in Docker su una EC2 `t4g.small`. La porta 7687
  accetta solo i task del backend; dal PC ci si arriva con il tunnel di Session
  Manager.
- **Cognito** gestisce l'accesso, **DynamoDB** tiene lo stato (conversazioni,
  checkpoint, riscontri, consumi), **Secrets Manager** le chiavi, **SES** la
  posta del dominio.
- Il modello e gli embedding stanno fuori da AWS: il gateway del modello e
  Voyage.

## I file

| File | A cosa serve |
|---|---|
| [`infrastruttura.yaml`](./infrastruttura.yaml) | Il template CloudFormation dello stack `GraphResponsa-dev`. Leggi la sezione qui sotto prima di usarlo. |
| [`Dockerfile`](./Dockerfile) | L'immagine del backend: solo Python, con le versioni fissate in [`vincoli-servizio.txt`](../vincoli-servizio.txt). Il frontend non ci entra. |
| [`rilascia-backend.ps1`](./rilascia-backend.ps1) | Costruisce l'immagine, la carica su ECR con l'etichetta del commit, fa ripartire il servizio ECS e aspetta che il rollout finisca. |
| [`rilascia-frontend.ps1`](./rilascia-frontend.ps1) | Build di Vite, caricamento su S3, invalidazione di CloudFront. |
| [`tunnel-neo4j.ps1`](./tunnel-neo4j.ps1) | Il tunnel dal PC a Neo4j: finché resta aperto, il grafo è su `bolt://localhost:7687`. |
| [`neo4j-avvio.sh`](./neo4j-avvio.sh) | Gli user data dell'istanza Neo4j: la prepara al primo avvio. |
| [`neo4j-copia-da-aura.py`](./neo4j-copia-da-aura.py) | La copia del grafo da Neo4j Aura all'istanza EC2, fatta nel settembre 2026 quando il grafo ha lasciato Aura. |
| [`configura_avvisi.py`](./configura_avvisi.py) | Gli allarmi e le email di avviso quando il sito smette di funzionare. Vedi "Avvisi" qui sotto. |
| [`configura_cognito.py`](./configura_cognito.py) | I testi delle email di Cognito, in italiano, e la protezione del pool dalla cancellazione. |
| [`configura_registro.py`](./configura_registro.py) | Il registro di chi fa cosa sull'account: un trail di CloudTrail. Vedi "Registro delle attività" qui sotto. |
| [`configura_posta.py`](./configura_posta.py) | La posta di `responsarsm.com` su SES: spedire dal dominio e ricevere sul dominio. |
| [`inoltro_posta.py`](./inoltro_posta.py) | Inoltra alla casella del team la posta che arriva a `@responsarsm.com`. |
| [`policy-squadra.json`](./policy-squadra.json) | I permessi del gruppo IAM degli sviluppatori. |

Come si rilascia: vedi la sezione "Rilasci" del [README principale](../README.md).

## Avvisi

Quattro allarmi scrivono a chi è iscritto ai loro canali SNS, dal 07/12/2026
un indirizzo personale che il repository non riporta, quando scattano e
quando rientrano: nessun task sano dietro il load
balancer, almeno un errore 5xx in cinque minuti, l'istanza di Neo4j che
fallisce i controlli di EC2, e il controllo di Route 53 su
`https://responsarsm.com/salute` che fallisce. Li crea e li controlla
[`configura_avvisi.py`](./configura_avvisi.py), che spiega anche cosa resta
scoperto: un Neo4j fermo dentro un'istanza viva non fa scattare niente.

## Registro delle attività

CloudTrail tiene da sé solo gli ultimi 90 giorni. Il trail
`graphresponsa-registro` copia gli eventi di gestione di tutte le regioni nel
bucket privato `graphresponsa-registro-<conto>`, che li tiene un anno: così si
può ricostruire chi ha cambiato cosa anche mesi dopo. Costa centesimi al
mese, perché la prima copia degli eventi di gestione è gratuita. Lo crea
[`configura_registro.py`](./configura_registro.py), con il profilo root.

## Header di sicurezza

Dal 07/12/2026 tutti i comportamenti di CloudFront usano la policy gestita
`Managed-SecurityHeadersPolicy`: HSTS per un anno, `X-Frame-Options:
SAMEORIGIN`, `X-Content-Type-Options: nosniff`, Referrer-Policy. La Content
Security Policy non c'è ancora.

## Lo stack non va aggiornato così com'è

Lo stack CloudFormation `GraphResponsa-dev` è fermo al 07/09/2026. Dopo, molte
cose sono cambiate fuori dallo stack:

- il grafo è passato da Aura a un'istanza EC2 creata a mano, che il template
  non contiene;
- il task è sceso a 0,25 vCPU, mentre lo stack ricorda ancora `CpuTask=512`,
  cioè 0,5 vCPU;
- il modello si cambia direttamente nella task definition, oggi
  `graphresponsa-api:7`;
- Cognito, la posta e la demo sono stati configurati con gli script qui sopra.

Il template a sua volta ha cose che lo stack non ha, come il load balancer
interno e il parametro `Modello`, e in più punti parla ancora di Aura e di
Anthropic. Aggiornare lo stack con questo file rimetterebbe in produzione la
configurazione di settembre: prima vanno riallineati template e risorse create
a mano.

## Backup del grafo

Le copie sono di due tipi.

- **Ogni notte**, alle 2:00 UTC, uno snapshot del disco dell'istanza Neo4j:
  una regola di Data Lifecycle Manager sul volume `graphresponsa-neo4j-dati`,
  attiva dal 22/09/2026, che tiene gli ultimi 7. È il disco com'era in
  quell'istante, come dopo un'interruzione di corrente: Neo4j riparte
  rileggendo i log delle transazioni. Nessuno l'ha ancora provato
  ripristinandolo.
- **A mano**, dal PC, con [`scripts/backup_grafo.py`](../scripts/backup_grafo.py):
  una copia logica di nodi, archi e vettori, fatta attraverso il tunnel a
  database acceso, che [`scripts/ripristina_grafo.py`](../scripts/ripristina_grafo.py)
  rimette in un Neo4j vuoto, e che è stata provata così. Le copie vanno nel
  bucket S3 privato `graphresponsa-backups`, versionato e con l'accesso
  pubblico bloccato.

Il dump di `neo4j-admin` non si usa: su Community vuole il database fermo, cioè
il sito giù.

## Costi

[docs/piano-costi-2026-10-02.md](../docs/piano-costi-2026-10-02.md) spiega la
spesa e il passaggio al load balancer interno.
