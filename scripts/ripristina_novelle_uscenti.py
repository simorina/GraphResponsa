"""
Riaggancia le novelle in partenza dai commi degli atti ricaricati da 15.

Fino all'08/10 15_ricostruisci_articoli.py ricollegava solo gli archi di novella
in ARRIVO sugli articoli dell'atto ricaricato. Quelli in partenza dai suoi commi
- la L-24-2022 che riscrive il Codice di Procedura Penale, legata da 23 agli
articoli del Codice - sparivano coi commi: la ricarica dell'08/10 ne ha persi
291. 15 ora li riaggancia da se' (novelle_uscenti); questo script lo fa a
posteriori da un backup di 15, sui commi che il grafo ha adesso: stesso testo,
o in mancanza stesso id. Gli archi dei gemelli (22) non si toccano: li
riscrive 22.

Uso:
    .venv/Scripts/python.exe scripts/ripristina_novelle_uscenti.py out/backup_15_20261008.json            # solo misura
    .venv/Scripts/python.exe scripts/ripristina_novelle_uscenti.py out/backup_15_20261008.json --scrivi
"""

import collections
import importlib.util
import json
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

_spec = importlib.util.spec_from_file_location("r15", RADICE / "src" / "15_ricostruisci_articoli.py")
r15 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r15)

Q_COMMI = """
MATCH (:Norma {id: $norma})-[:HA_ARTICOLO]->(a:Articolo)-[:HA_COMMA]->(c:Comma)
RETURN a.id AS id, collect({id: c.id, testo: c.testo}) AS commi
"""

Q_GIA = """
UNWIND $archi AS x
MATCH (:Comma {id: x.da})-[r:CITA_ARTICOLO]->(:Articolo {id: x.verso})
WHERE r.origine = x.proprieta.origine
RETURN count(*) AS n
"""


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    scrivi = "--scrivi" in sys.argv
    backup = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    g = r15.grafo()
    tutti, persi, per_origine, per_atto = [], 0, collections.Counter(), collections.Counter()
    for b in backup:
        nuovo = {"articoli": [dict(r) for r in g.query(Q_COMMI, {"norma": b["norma"]})]}
        archi, senza = r15.novelle_uscenti(b["articoli"], nuovo)
        tutti += archi
        persi += senza
        per_atto[b["norma"]] += len(archi)
        for a in archi:
            per_origine[a["proprieta"]["origine"]] += 1
    gia = sum(r["n"] for r in g.query(Q_GIA, {"archi": tutti})) if tutti else 0
    print(f"  novelle in partenza nel backup, da riagganciare: {len(tutti)} (gia' nel grafo: {gia})")
    print(f"  senza un comma col testo o l'id di prima: {persi}")
    for o, n in per_origine.most_common():
        print(f"    {o}: {n}")
    print(f"  atti: {', '.join(f'{k} {v}' for k, v in per_atto.most_common(8) if v)}")
    if not scrivi:
        print("\n  Nulla scritto. Aggiungi --scrivi per applicare.")
        return
    for i in range(0, len(tutti), 500):
        g.query(r15.Q_NOVELLE_USCENTI, {"archi": tutti[i:i + 500]})
    dopo = sum(r["n"] for r in g.query(Q_GIA, {"archi": tutti})) if tutti else 0
    print(f"\n  scritti: ora nel grafo {dopo} su {len(tutti)}")


if __name__ == "__main__":
    main()
