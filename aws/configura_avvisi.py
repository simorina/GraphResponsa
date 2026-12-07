"""
Gli avvisi: un'email quando il sito smette di funzionare, e una quando torna.

Uso (con una sessione `aws login --profile root` attiva):
    python aws/configura_avvisi.py              mostra cosa c'e', non cambia niente
    python aws/configura_avvisi.py conferma     crea o aggiorna canali, controllo e allarmi;
                                                con AVVISI_A=<email> iscrive anche quell'indirizzo
    python aws/configura_avvisi.py prova        fa scattare per finta un allarme, per
                                                vedere arrivare l'email

Fino al 07/12/2026 gli unici allarmi erano quelli dello scaling automatico: se
il backend cadeva, lo si scopriva dagli utenti. Ora quattro allarmi scrivono
a chi e' iscritto ai canali quando scattano e quando rientrano:

  graphresponsa-backend-senza-task-sani  nessun task sano dietro il load
      balancer interno per tre minuti di fila.
  graphresponsa-errori-5xx  almeno un 5xx in cinque minuti, del backend o del
      load balancer. Nella settimana prima ce n'erano stati zero su 70
      richieste: uno solo e' gia' una notizia.
  graphresponsa-neo4j-istanza  l'istanza di Neo4j fallisce i controlli di
      stato di EC2 per due minuti, o non manda piu' la metrica (spenta).
  graphresponsa-sito-irraggiungibile  il controllo di Route 53 su
      https://responsarsm.com/salute fallisce per tre minuti: e' l'unico che
      guarda il percorso intero, DNS e CloudFront compresi, come lo vede chi
      apre il sito.

Cosa resta scoperto: /salute di proposito non interroga Neo4j, e l'allarme
sull'istanza vede la macchina, non il processo. Un Neo4j fermo dentro
un'istanza viva si vede dalle consultazioni che falliscono, non da qui.

Perche' il profilo root: l'utente di tutti i giorni non ha permessi su SNS ne'
su Route 53. Con quel profilo i passi che ne hanno bisogno si fermano e lo
dicono; gli allarmi del backend li puo' creare anche lui.

Perche' due canali con lo stesso nome: le metriche dei controlli di Route 53
stanno in us-east-1, e un allarme avvisa solo un canale della sua regione.
Ogni iscrizione chiede la sua conferma con un'email: finche' non si apre il
link, a quell'indirizzo non arriva niente.

A chi arrivano: dal 07/12/2026 a un indirizzo personale, che qui non si
scrive perche' il repository e' pubblico. Lo si passa in AVVISI_A quando lo si
iscrive; lo script senza argomenti mostra tutti gli iscritti e se hanno
confermato.
"""
import os
import sys
import uuid

import boto3
from botocore.exceptions import ClientError

AVVISI = os.environ.get("AVVISI_A", "").strip()
CANALE = "graphresponsa-avvisi"
REGIONE = "eu-central-1"
REGIONE_ROUTE53 = "us-east-1"      # dove Route 53 pubblica le sue metriche
SITO = "responsarsm.com"
PERCORSO = "/salute"
BILANCIATORE = "graphresponsa-alb-interno"
GRUPPO = "graphresponsa-interno"
ISTANZA_NEO4J = "graphresponsa-neo4j"    # il tag Name dell'istanza
TAG = [{"Key": "Progetto", "Value": "GraphResponsa"},
       {"Key": "Ambiente", "Value": "dev"}]

comando = sys.argv[1] if len(sys.argv) > 1 else ""
if comando not in ("", "conferma", "prova"):
    sys.exit(__doc__)
CONFERMA = comando == "conferma"

# Il profilo si puo' cambiare per una lettura (PROFILO_AWS=readonly), ma per
# `conferma` serve root: vedi sopra.
sessione = boto3.Session(profile_name=os.environ.get("PROFILO_AWS", "root"))
conto = sessione.client("sts").get_caller_identity()["Account"]
mancano_permessi = []


def permesso_negato(e):
    return e.response["Error"]["Code"] in (
        "AccessDenied", "AccessDeniedException", "AuthorizationError",
        "UnauthorizedOperation")


def passo(nome, funzione):
    """Un passo che, senza permessi, si ferma e lo dice invece di far cadere
    tutto lo script."""
    try:
        return funzione()
    except ClientError as e:
        if not permesso_negato(e):
            raise
        print(f"   {nome}: questo profilo non ha i permessi ({e.response['Error']['Code']})")
        mancano_permessi.append(nome)
        return None


def canale(regione):
    sns = sessione.client("sns", region_name=regione)
    arn = f"arn:aws:sns:{regione}:{conto}:{CANALE}"
    esistenti = [t["TopicArn"] for p in sns.get_paginator("list_topics").paginate()
                 for t in p["Topics"]]
    if arn not in esistenti:
        if not CONFERMA:
            print(f"   canale {regione}: manca")
            return arn
        sns.create_topic(Name=CANALE, Tags=TAG)
        print(f"   canale {regione}: creato")
    iscrizioni = [s for p in sns.get_paginator("list_subscriptions_by_topic").paginate(TopicArn=arn)
                  for s in p["Subscriptions"]]
    if AVVISI and CONFERMA and AVVISI not in [s["Endpoint"] for s in iscrizioni]:
        # Iscrivere due volte lo stesso indirizzo rimanderebbe l'email di
        # conferma: si iscrive solo se manca.
        sns.subscribe(TopicArn=arn, Protocol="email", Endpoint=AVVISI)
        iscrizioni.append({"Endpoint": AVVISI, "SubscriptionArn": "PendingConfirmation"})
    for s in iscrizioni:
        # Un'iscrizione non confermata sparisce da sola dopo tre giorni.
        confermata = s["SubscriptionArn"].startswith("arn:")
        print(f"   canale {regione} -> {s['Endpoint']}: "
              f"{'confermato' if confermata else 'IN ATTESA: apri il link nell email di conferma'}")
    if not any(s["SubscriptionArn"].startswith("arn:") for s in iscrizioni):
        print(f"   canale {regione}: NESSUNO lo riceve confermato"
              + ("" if iscrizioni else ": rilancia `conferma` con AVVISI_A=<email>"))
    return arn


def controllo_sito():
    r53 = sessione.client("route53")
    for p in r53.get_paginator("list_health_checks").paginate():
        for h in p["HealthChecks"]:
            c = h["HealthCheckConfig"]
            if (c["Type"] == "HTTPS" and c.get("FullyQualifiedDomainName") == SITO
                    and c.get("ResourcePath") == PERCORSO):
                print(f"   controllo https://{SITO}{PERCORSO}: c'e' ({h['Id']})")
                return h["Id"]
    if not CONFERMA:
        print(f"   controllo https://{SITO}{PERCORSO}: manca")
        return None
    h = r53.create_health_check(
        CallerReference=str(uuid.uuid4()),
        HealthCheckConfig={
            "Type": "HTTPS", "FullyQualifiedDomainName": SITO, "Port": 443,
            "ResourcePath": PERCORSO,
            # CloudFront sceglie il certificato dal nome chiesto: senza SNI
            # risponderebbe con quello sbagliato e il controllo fallirebbe
            # sempre.
            "EnableSNI": True,
            # 30 secondi e non 10: l'intervallo veloce si paga a parte, e
            # tre minuti per accorgersene bastano.
            "RequestInterval": 30, "FailureThreshold": 3,
        })["HealthCheck"]
    r53.change_tags_for_resource(ResourceType="healthcheck", ResourceId=h["Id"],
                                 AddTags=[{"Key": "Name", "Value": "graphresponsa-salute"}] + TAG)
    print(f"   controllo https://{SITO}{PERCORSO}: creato ({h['Id']})")
    return h["Id"]


def dimensioni_backend():
    elb = sessione.client("elbv2", region_name=REGIONE)
    lb = elb.describe_load_balancers(Names=[BILANCIATORE])["LoadBalancers"][0]["LoadBalancerArn"]
    tg = elb.describe_target_groups(Names=[GRUPPO])["TargetGroups"][0]["TargetGroupArn"]
    return ({"Name": "LoadBalancer", "Value": lb.split(":loadbalancer/")[1]},
            {"Name": "TargetGroup", "Value": tg.split(":")[-1]})


def istanza_neo4j():
    ec2 = sessione.client("ec2", region_name=REGIONE)
    r = ec2.describe_instances(Filters=[
        {"Name": "tag:Name", "Values": [ISTANZA_NEO4J]},
        {"Name": "instance-state-name", "Values": ["running", "stopped"]}])
    istanze = [i["InstanceId"] for x in r["Reservations"] for i in x["Instances"]]
    assert len(istanze) == 1, f"attesa una sola istanza {ISTANZA_NEO4J}, trovate {istanze}"
    return istanze[0]


def allarmi(canale_eu, canale_us, controllo):
    lb, tg = dimensioni_backend()
    avvisa = {"AlarmActions": [canale_eu], "OKActions": [canale_eu], "Tags": TAG}
    definizioni = [
        (REGIONE, dict(
            AlarmName="graphresponsa-backend-senza-task-sani",
            AlarmDescription="Nessun task sano dietro il load balancer interno per "
                             "tre minuti: il sito risponde 502/503. Vedi aws/configura_avvisi.py.",
            Namespace="AWS/ApplicationELB", MetricName="HealthyHostCount",
            Dimensions=[lb, tg], Statistic="Minimum", Period=60,
            EvaluationPeriods=3, DatapointsToAlarm=3, Threshold=1,
            ComparisonOperator="LessThanThreshold",
            TreatMissingData="breaching", **avvisa)),
        (REGIONE, dict(
            AlarmName="graphresponsa-errori-5xx",
            AlarmDescription="Almeno un 5xx in cinque minuti, del backend o del "
                             "load balancer. Vedi i log in /ecs/graphresponsa.",
            Metrics=[
                {"Id": "backend", "ReturnData": False, "MetricStat": {
                    "Metric": {"Namespace": "AWS/ApplicationELB",
                               "MetricName": "HTTPCode_Target_5XX_Count", "Dimensions": [lb]},
                    "Period": 300, "Stat": "Sum"}},
                {"Id": "bilanciatore", "ReturnData": False, "MetricStat": {
                    "Metric": {"Namespace": "AWS/ApplicationELB",
                               "MetricName": "HTTPCode_ELB_5XX_Count", "Dimensions": [lb]},
                    "Period": 300, "Stat": "Sum"}},
                {"Id": "errori", "ReturnData": True, "Label": "5xx in cinque minuti",
                 "Expression": "FILL(backend, 0) + FILL(bilanciatore, 0)"},
            ],
            EvaluationPeriods=1, Threshold=1,
            ComparisonOperator="GreaterThanOrEqualToThreshold",
            TreatMissingData="notBreaching", **avvisa)),
        (REGIONE, dict(
            AlarmName="graphresponsa-neo4j-istanza",
            AlarmDescription="L'istanza di Neo4j fallisce i controlli di stato di EC2, "
                             "o e' spenta. Il processo Neo4j dentro non e' coperto.",
            Namespace="AWS/EC2", MetricName="StatusCheckFailed",
            Dimensions=[{"Name": "InstanceId", "Value": istanza_neo4j()}],
            Statistic="Maximum", Period=60, EvaluationPeriods=2,
            DatapointsToAlarm=2, Threshold=1,
            ComparisonOperator="GreaterThanOrEqualToThreshold",
            TreatMissingData="breaching", **avvisa)),
    ]
    if controllo:
        definizioni.append((REGIONE_ROUTE53, dict(
            AlarmName="graphresponsa-sito-irraggiungibile",
            AlarmDescription=f"Il controllo di Route 53 su https://{SITO}{PERCORSO} "
                             "fallisce da tre minuti: il sito non risponde a chi lo apre.",
            Namespace="AWS/Route53", MetricName="HealthCheckStatus",
            Dimensions=[{"Name": "HealthCheckId", "Value": controllo}],
            Statistic="Minimum", Period=60, EvaluationPeriods=3,
            DatapointsToAlarm=3, Threshold=1,
            ComparisonOperator="LessThanThreshold", TreatMissingData="breaching",
            AlarmActions=[canale_us], OKActions=[canale_us], Tags=TAG)))
    else:
        print("   graphresponsa-sito-irraggiungibile: aspetta il controllo di Route 53")

    for regione, d in definizioni:
        cw = sessione.client("cloudwatch", region_name=regione)
        if CONFERMA:
            passo(d["AlarmName"], lambda: cw.put_metric_alarm(**d))
        trovati = cw.describe_alarms(AlarmNames=[d["AlarmName"]])["MetricAlarms"]
        stato = trovati[0]["StateValue"] if trovati else "manca"
        print(f"   {d['AlarmName']:<40} {stato}")


if comando == "prova":
    # Lo stato torna quello vero alla valutazione successiva, entro cinque
    # minuti: arrivano due email, ALARM e poi OK.
    cw = sessione.client("cloudwatch", region_name=REGIONE)
    cw.set_alarm_state(AlarmName="graphresponsa-errori-5xx", StateValue="ALARM",
                       StateReason="Prova di configura_avvisi.py: nessun guasto vero.")
    print(f"graphresponsa-errori-5xx messo in ALARM per prova: l'email deve arrivare "
          f"agli iscritti confermati entro un paio di minuti, e quella di rientro entro cinque.")
    sys.exit(0)

print("== canali")
canale_eu = passo(f"canale {REGIONE}", lambda: canale(REGIONE)) or \
    f"arn:aws:sns:{REGIONE}:{conto}:{CANALE}"
canale_us = passo(f"canale {REGIONE_ROUTE53}", lambda: canale(REGIONE_ROUTE53)) or \
    f"arn:aws:sns:{REGIONE_ROUTE53}:{conto}:{CANALE}"
print("== controllo del sito")
controllo = passo("controllo del sito", controllo_sito)
print("== allarmi")
allarmi(canale_eu, canale_us, controllo)
if mancano_permessi:
    print(f"\nFermati per permessi: {', '.join(mancano_permessi)}. "
          f"Rilancia con una sessione `aws login --profile root` attiva.")
    sys.exit(1)
if not CONFERMA:
    print("\nNiente cambiato. `conferma` per applicare.")
