"""Stockage des fichiers de l'appli (audios enregistrés, PDF, transcriptions) dans les releases GitHub.

GitHub limite une release à 1 000 fichiers : le stockage est donc réparti sur « cours », puis « cours-2 »,
« cours-3 »… créées au besoin. Un fichier déjà rangé est remplacé là où il se trouve ; un nouveau fichier
va dans la première release qui a encore de la place.

    python3 outils/stockage.py deposer FICHIER...       # range (ou remplace) des fichiers
    python3 outils/stockage.py telecharger NOM DOSSIER  # récupère un fichier, où qu'il soit (code 1 s'il n'existe pas)
    python3 outils/stockage.py supprimer NOM...         # retire des fichiers
    python3 outils/stockage.py noms                     # liste tous les fichiers rangés
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

DEPOT = os.environ.get("GITHUB_REPOSITORY", "eyoubbouarfa/savoir_Sami_Al_Athary")
PLACE = 970  # marge sous la limite de 1 000 : plusieurs machines déposent en même temps
NOTES = "Audios enregistrés depuis l'appli, PDF et transcriptions des cours. Ne pas supprimer : l'appli lit les fichiers ici."


def gh(*args, check=True):
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=check)


def etiquette(n):
    return "cours" if n == 1 else f"cours-{n}"


def releases():
    """{étiquette: [noms des fichiers]} pour cours, cours-2, … dans l'ordre."""
    lignes = gh("api", f"repos/{DEPOT}/releases", "--paginate", "--jq", '.[] | "\\(.tag_name) \\(.id)"').stdout.split("\n")
    trouvees = {l.split()[0]: l.split()[1] for l in lignes if l.strip() and re.fullmatch(r"cours(-\d+)?", l.split()[0])}
    res = {}
    n = 1
    while etiquette(n) in trouvees:
        rid = trouvees[etiquette(n)]
        noms = gh("api", f"repos/{DEPOT}/releases/{rid}/assets?per_page=100", "--paginate", "--jq", ".[].name").stdout.split()
        res[etiquette(n)] = noms
        n += 1
    return res


def ecrire_index(rel):
    """data/stockage.json : la liste des releases, lue par le serveur pour trouver un fichier (aucune limite de nombre)."""
    f = Path(__file__).resolve().parent.parent / "data" / "stockage.json"
    contenu = json.dumps({"etiquettes": list(rel)}, ensure_ascii=False)
    if not f.exists() or f.read_text(encoding="utf-8") != contenu:
        f.write_text(contenu, encoding="utf-8")


def ou_est(nom, rel=None):
    rel = rel if rel is not None else releases()
    return next((t for t, noms in rel.items() if nom in noms), None)


def deposer(fichiers):
    rel = releases()
    for f in fichiers:
        nom = Path(f).name
        t = ou_est(nom, rel)
        essais = 0
        while True:
            if t is None:
                t = next((t for t, noms in rel.items() if len(noms) < PLACE), None)
            if t is None:
                t = etiquette(len(rel) + 1)
                if gh("release", "view", t, check=False).returncode:
                    gh("release", "create", t, "--title", f"Cours : audios et PDF ({len(rel) + 1})", "--notes", NOTES, check=False)
                rel[t] = []
                ecrire_index(rel)
            r = gh("release", "upload", t, str(f), "--clobber", check=False)
            if r.returncode == 0:
                rel[t].append(nom)
                print(f"{nom} → {t}")
                break
            essais += 1
            if "1000 assets" not in r.stderr or essais > 3:
                sys.exit(f"Dépôt impossible de {nom} : {r.stderr.strip()}")
            rel[t] = rel[t] + ["plein"] * PLACE  # cette release est pleine : on passe à la suivante
            t = None


def telecharger(nom, dossier):
    t = ou_est(nom)
    if t is None:
        print(f"{nom} introuvable")
        return 1
    return gh("release", "download", t, "-p", nom, "-D", dossier, "--clobber", check=False).returncode


def supprimer(noms):
    rel = releases()
    for nom in noms:
        t = ou_est(nom, rel)
        if t:
            gh("release", "delete-asset", t, nom, "--yes", check=False)


if __name__ == "__main__":
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "deposer":
        deposer(args)
    elif cmd == "telecharger":
        sys.exit(telecharger(args[0], args[1] if len(args) > 1 else "."))
    elif cmd == "supprimer":
        supprimer(args)
    elif cmd == "noms":
        print("\n".join(n for noms in releases().values() for n in noms))
    else:
        sys.exit(__doc__)
