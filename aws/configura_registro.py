"""
Il registro di chi fa cosa sull'account AWS: un trail di CloudTrail che copia
gli eventi di gestione in un bucket S3 e li tiene un anno.

Uso (con una sessione `aws login --profile root` attiva):
    python aws/configura_registro.py              mostra cosa c'e', non cambia niente
    python aws/configura_registro.py conferma     crea o aggiorna bucket e trail

Fino al 07/12/2026 c'era solo la cronologia che CloudTrail tiene da se': gli
ultimi 90 giorni, poi sparisce. Il trail ne fa una copia che resta, cosi' si
puo' ricostruire chi ha cambiato cosa anche mesi dopo: una regola di
sicurezza modificata, un segreto letto, una tabella cancellata.

Cosa registra: gli eventi di gestione, in lettura e in scrittura, di tutte le
regioni, compresi IAM, CloudFront e Route 53 che stanno in us-east-1. Non i
data event, cioe' le singole letture e scritture di oggetti S3 o di righe
DynamoDB: si pagano a evento, e qui non servono.

Quanto costa: la prima copia degli eventi di gestione e' gratuita; si paga
lo spazio nel bucket, pochi MB al mese, cioe' centesimi. I file piu' vecchi di
GIORNI si cancellano da soli.

L'integrita': con la validazione accesa CloudTrail scrive ogni ora un
riepilogo firmato dei file consegnati, e `aws cloudtrail validate-logs` dice
se qualcuno ne ha cambiato o tolto uno.

Perche' il profilo root: l'utente di tutti i giorni non ha permessi su
CloudTrail. Il bucket lo puo' preparare anche lui (PROFILO_AWS=default): il
passo del trail allora si ferma e lo dice.
"""
import json
import os
import sys

import boto3
from botocore.exceptions import ClientError

REGIONE = "eu-central-1"
TRAIL = "graphresponsa-registro"
GIORNI = 365
TAG = [{"Key": "Progetto", "Value": "GraphResponsa"},
       {"Key": "Ambiente", "Value": "dev"}]

comando = sys.argv[1] if len(sys.argv) > 1 else ""
if comando not in ("", "conferma"):
    sys.exit(__doc__)
CONFERMA = comando == "conferma"

sessione = boto3.Session(profile_name=os.environ.get("PROFILO_AWS", "root"), region_name=REGIONE)
conto = sessione.client("sts").get_caller_identity()["Account"]
# I nomi dei bucket sono unici in tutto S3: il numero del conto evita di
# trovarlo gia' preso da qualcun altro.
BUCKET = f"graphresponsa-registro-{conto}"
ARN_TRAIL = f"arn:aws:cloudtrail:{REGIONE}:{conto}:trail/{TRAIL}"
s3 = sessione.client("s3")
ct = sessione.client("cloudtrail")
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


def politica():
    """CloudTrail puo' scrivere nel bucket solo per questo trail, e solo
    sotto AWSLogs/<conto>/; nessuno ci arriva senza HTTPS."""
    bucket = f"arn:aws:s3:::{BUCKET}"
    da_questo_trail = {"aws:SourceArn": ARN_TRAIL}
    return {
        "Version": "2012-10-17",
        "Statement": [
            {"Sid": "CloudTrailLeggeAcl", "Effect": "Allow",
             "Principal": {"Service": "cloudtrail.amazonaws.com"},
             "Action": "s3:GetBucketAcl", "Resource": bucket,
             "Condition": {"StringEquals": da_questo_trail}},
            {"Sid": "CloudTrailScrive", "Effect": "Allow",
             "Principal": {"Service": "cloudtrail.amazonaws.com"},
             "Action": "s3:PutObject", "Resource": f"{bucket}/AWSLogs/{conto}/*",
             "Condition": {"StringEquals": {"s3:x-amz-acl": "bucket-owner-full-control",
                                            **da_questo_trail}}},
            {"Sid": "SoloHttps", "Effect": "Deny", "Principal": "*", "Action": "s3:*",
             "Resource": [bucket, f"{bucket}/*"],
             "Condition": {"Bool": {"aws:SecureTransport": "false"}}},
        ]}


SCADENZA = {"Rules": [{
    "ID": f"cancella-dopo-{GIORNI}-giorni", "Status": "Enabled",
    "Filter": {"Prefix": "AWSLogs/"}, "Expiration": {"Days": GIORNI}}]}


def leggi(funzione, se_manca):
    """Un'impostazione del bucket che puo' non esserci ancora."""
    try:
        return funzione()
    except ClientError as e:
        if e.response["Error"]["Code"] not in (
                "NoSuchPublicAccessBlockConfiguration", "NoSuchLifecycleConfiguration", "NoSuchBucketPolicy"):
            raise
        return se_manca


def contenitore():
    """Il bucket: privato, cifrato, con la politica e la scadenza. Dice se
    c'e' (alla fine del passo)."""
    try:
        s3.head_bucket(Bucket=BUCKET)
        esiste = True
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
            raise
        esiste = False
    if not esiste and not CONFERMA:
        print(f"   bucket {BUCKET}: manca")
        return False
    if CONFERMA:
        if not esiste:
            s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGIONE})
            s3.get_waiter("bucket_exists").wait(Bucket=BUCKET)
            print(f"   bucket {BUCKET}: creato")
        # Tutto idempotente: rimettere le stesse impostazioni non cambia niente.
        s3.put_public_access_block(Bucket=BUCKET, PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True,
            "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
        s3.put_bucket_encryption(Bucket=BUCKET, ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
        s3.put_bucket_tagging(Bucket=BUCKET, Tagging={"TagSet": TAG})
        s3.put_bucket_lifecycle_configuration(Bucket=BUCKET, LifecycleConfiguration=SCADENZA)
        s3.put_bucket_policy(Bucket=BUCKET, Policy=json.dumps(politica()))

    blocco = leggi(lambda: s3.get_public_access_block(Bucket=BUCKET)["PublicAccessBlockConfiguration"], {})
    giorni = [r["Expiration"]["Days"] for r in
              leggi(lambda: s3.get_bucket_lifecycle_configuration(Bucket=BUCKET)["Rules"], [])]
    uguale = leggi(lambda: json.loads(s3.get_bucket_policy(Bucket=BUCKET)["Policy"]), None) == politica()
    print(f"   bucket {BUCKET}: accesso pubblico bloccato {bool(blocco) and all(blocco.values())}, "
          f"scadenza {giorni} giorni, politica {'giusta' if uguale else 'DIVERSA da quella dello script'}")
    return True


def registro():
    trovati = [t for t in ct.describe_trails(includeShadowTrails=False)["trailList"]
               if t["Name"] == TRAIL]
    altri = [t["Name"] for t in ct.describe_trails(includeShadowTrails=True)["trailList"]
             if t["Name"] != TRAIL]
    if altri:
        # Una seconda copia degli eventi di gestione si paga.
        print(f"   altri trail sull'account: {', '.join(sorted(set(altri)))}")
    voluto = {"S3BucketName": BUCKET, "IsMultiRegionTrail": True,
              "IncludeGlobalServiceEvents": True, "EnableLogFileValidation": True}
    if not trovati:
        if not CONFERMA:
            print(f"   trail {TRAIL}: manca")
            return
        # Le impostazioni predefinite degli eventi sono quelle volute: tutti
        # gli eventi di gestione, in lettura e in scrittura, niente data event.
        ct.create_trail(Name=TRAIL, TagsList=TAG, **voluto)
        print(f"   trail {TRAIL}: creato")
    else:
        t = trovati[0]
        attuale = {"S3BucketName": t.get("S3BucketName"), "IsMultiRegionTrail": t.get("IsMultiRegionTrail"),
                   "IncludeGlobalServiceEvents": t.get("IncludeGlobalServiceEvents"),
                   "EnableLogFileValidation": t.get("LogFileValidationEnabled")}
        if attuale != voluto:
            if CONFERMA:
                ct.update_trail(Name=TRAIL, **voluto)
                print(f"   trail {TRAIL}: aggiornato")
            else:
                print(f"   trail {TRAIL}: impostazioni diverse da quelle volute: {attuale}")
    stato = ct.get_trail_status(Name=TRAIL)
    if not stato["IsLogging"] and CONFERMA:
        ct.start_logging(Name=TRAIL)
        stato = ct.get_trail_status(Name=TRAIL)
    print(f"   trail {TRAIL}: {'registra' if stato['IsLogging'] else 'FERMO'}")
    if stato.get("LatestDeliveryTime"):
        print(f"   ultima consegna nel bucket: {stato['LatestDeliveryTime']:%d/%m/%Y %H:%M}")
    else:
        print("   nessuna consegna ancora: la prima arriva entro un quarto d'ora")
    if stato.get("LatestDeliveryError"):
        print(f"   ERRORE di consegna: {stato['LatestDeliveryError']}")


print("== bucket")
c_e = passo("bucket", contenitore)
print("== trail")
if c_e:
    passo("trail", registro)
else:
    print("   aspetta il bucket")
if mancano_permessi:
    print(f"\nFermati per permessi: {', '.join(mancano_permessi)}. "
          f"Rilancia con una sessione `aws login --profile root` attiva.")
    sys.exit(1)
if not CONFERMA:
    print("\nNiente cambiato. `conferma` per applicare.")
