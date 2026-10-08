"""
Toglie dal grafo una scheda doppia che 11_doppioni.py non riconosce.

11 raggruppa le schede per id canonico, e due schede dello stesso atto con id
diversi gli sfuggono. Il confronto col bucket S3 del 08/10 ne ha trovata una:
DL-170-2013 e' la Legge 18 dicembre 2013 n.170 (rendiconto generale), la
stessa di L-170-2013, caricata una seconda volta col tipo letto male
("Legge orginaria" sul portale). Nessuno la cita.

Come 11: l'elenco di cio' che sparisce si scrive PRIMA di cancellare, in
out/doppioni_rimossi.json, ma qui si aggiunge a quello che c'e' invece di
riscriverlo. Si rifiuta di togliere una scheda citata da altri atti o legata
a un gemello (COORDINA, RATIFICA): li' serve guardare a mano.

Uso:
    .venv/Scripts/python.exe scripts/rimuovi_doppione.py DL-170-2013 --tenuto L-170-2013            # solo misura
    .venv/Scripts/python.exe scripts/rimuovi_doppione.py DL-170-2013 --tenuto L-170-2013 --scrivi
"""

import argparse
import json
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

from src.agente.strumenti import grafo  # noqa: E402

ELENCO = RADICE / "out" / "doppioni_rimossi.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("id")
    ap.add_argument("--tenuto", required=True, help="la scheda che resta")
    ap.add_argument("--scrivi", action="store_true")
    args = ap.parse_args()

    g = grafo()
    stato = g.query("""
        MATCH (n:Norma {id: $id})
        OPTIONAL MATCH (n)-[:HA_ARTICOLO]->(a:Articolo)
        OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
        RETURN n.titolo AS titolo, count(DISTINCT a) AS articoli, count(c) AS commi,
               COUNT { ()-[:CITA]->(n) } + COUNT { (n)-[:HA_ARTICOLO]->()<-[:CITA_ARTICOLO]-() } AS citata,
               COUNT { (n)-[:COORDINA|RATIFICA]-() } AS gemelli
    """, {"id": args.id})
    tenuto = g.query("MATCH (n:Norma {id: $id}) WHERE n.caricata RETURN n.titolo AS titolo", {"id": args.tenuto})
    if not stato:
        sys.exit(f"{args.id} non e' nel grafo")
    if not tenuto:
        sys.exit(f"la scheda da tenere {args.tenuto} non e' nel grafo o non e' caricata")
    s = stato[0]
    print(f"  togliere: {args.id} - {s['titolo']} ({s['articoli']} articoli, {s['commi']} commi)")
    print(f"  resta:    {args.tenuto} - {tenuto[0]['titolo']}")
    if s["citata"] or s["gemelli"]:
        sys.exit(f"  NON si toglie: citata {s['citata']} volte, legata a {s['gemelli']} gemelli. Va guardata a mano.")
    if not args.scrivi:
        print("\n  Nulla cancellato. Aggiungi --scrivi per applicare al grafo.")
        return

    elenco = json.loads(ELENCO.read_text(encoding="utf-8")) if ELENCO.exists() else []
    if not any(x["id"] == args.id for x in elenco):
        elenco.append({"id": args.id, "titolo": s["titolo"], "articoli": s["articoli"],
                       "commi": s["commi"], "citata": s["citata"], "tenuto": args.tenuto})
        ELENCO.write_text(json.dumps(elenco, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  aggiunto a {ELENCO.relative_to(RADICE)}")
    g.query("""
        MATCH (n:Norma {id: $id})
        OPTIONAL MATCH (n)-[:HA_ARTICOLO]->(a:Articolo)
        OPTIONAL MATCH (a)-[:HA_COMMA]->(c:Comma)
        OPTIONAL MATCH (c)-[:HA_FRAMMENTO]->(f)
        DETACH DELETE f, c, a, n
    """, {"id": args.id})
    rimasto = g.query("MATCH (n:Norma {id: $id}) RETURN count(n) AS n", {"id": args.id})[0]["n"]
    print(f"  {args.id} ancora nel grafo: {bool(rimasto)}")


if __name__ == "__main__":
    main()
