"""Prépare un compte de démonstration pour tester Dicto en quelques minutes.

Crée (ou réutilise) un compte, remplit « Mon entreprise » avec des informations FICTIVES,
ajoute un logo, envoie les documents d'exemple et crée deux devis :
  1. un devis complet, prêt à être mis en PDF et envoyé ;
  2. un devis avec des lignes « à vérifier » et « à compléter », pour tester la relecture.

L'API doit tourner (uvicorn sur le port 8001). Usage, depuis le dossier backend :
    python scripts/preparer_demo.py
    python scripts/preparer_demo.py --email moi@exemple.fr --exemples ~/dicto-exemples
"""
import argparse
import io
import sys
from pathlib import Path

import httpx
from PIL import Image, ImageDraw

MOT_DE_PASSE = "Demo-Dicto-2026!"

PROFIL = {
    "nom": "Plomberie Martin",
    "forme_juridique": "EI",
    "adresse": "12 rue des Artisans",
    "code_postal": "31140",
    "ville": "Montberon",
    "telephone": "06 12 34 56 78",
    "siret": "12345678900015",  # fictif, clé valide
    "tva_intracom": "FR32123456789",  # fictif, clé calculée sur le SIREN : obligatoire pour facturer
    "immatriculation": "RM 123 456 789 Toulouse",  # fictif
    "assurance_nom": "Assurance Exemple Pro",
    "assurance_coordonnees": "1 place de l'Exemple, 75000 Paris",
    "assurance_contrat": "DEC-000000",
    "assurance_zone": "France métropolitaine",
    "mediateur_nom": "Médiateur Exemple",
    "mediateur_site": "www.mediateur-exemple.fr",
    "validite_jours": 30,
    "devis_gratuit": True,
}

DEVIS_PRET = {
    "titre": "Salle de bain – douche à l'italienne",
    "client": "M. Martin",
    "adresse": "8 rue des Lilas, 31130 Balma",
    "delai": "Début en mars, 3 jours de travaux",
    "dictee": "Salle de bain chez M. Martin à Balma, dépose de la baignoire, receveur 120 par 90, paroi vitrée, début en mars.",
    "taux_tva": 10,
    "lignes": [
        {"libelle": "Dépose baignoire + évacuation des gravats", "quantite": 1, "unite": "forfait", "prix_unitaire": 280, "statut": "valide"},
        {"libelle": "Receveur extra-plat 120x90 blanc (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389, "statut": "valide"},
        {"libelle": "Pose receveur extra-plat + raccordement", "quantite": 1, "unite": "forfait", "prix_unitaire": 320, "statut": "valide"},
        {"libelle": "Paroi vitrée fixe 90 cm (PAR-FIX90)", "quantite": 1, "unite": "u", "prix_unitaire": 320, "statut": "valide"},
        {"libelle": "Pose paroi vitrée", "quantite": 1, "unite": "forfait", "prix_unitaire": 120, "statut": "valide"},
    ],
    "suggestions": [],
}

DEVIS_A_RELIRE = {
    "titre": "Remplacement chauffe-eau 200 L",
    "client": "Mme Roux",
    "adresse": "3 allée des Pins, 31140 Aucamville",
    "dictee": "Chez Mme Roux à Aucamville, remplacer le chauffe-eau par un 200 litres, groupe de sécurité neuf.",
    "taux_tva": 10,
    "lignes": [
        {"libelle": "Chauffe-eau électrique 200 L", "quantite": 1, "unite": "u", "prix_unitaire": 0, "statut": "a_completer"},
        {"libelle": "Groupe de sécurité", "quantite": 1, "unite": "u", "prix_unitaire": 38, "statut": "valide"},
        {"libelle": "Main d'œuvre", "quantite": 12, "unite": "h", "prix_unitaire": 55, "statut": "a_verifier",
         "remarque": "Quantité non dictée : à vérifier."},
    ],
    "suggestions": [{"libelle": "Évacuation de l'ancien chauffe-eau", "raison": "Exemple de suggestion"}],
}


def categorie(nom: str) -> str:
    if nom.lower().startswith("devis"):
        return "ancien_devis"
    if "cgv" in nom.lower():
        return "legal"
    return "tarifs"


def logo() -> bytes:
    img = Image.new("RGB", (480, 160), "white")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, 160, 159), radius=34, fill=(29, 78, 216))
    d.text((62, 70), "PM", fill="white")
    d.text((185, 70), "PLOMBERIE MARTIN", fill=(15, 23, 42))
    sortie = io.BytesIO()
    img.save(sortie, format="PNG")
    return sortie.getvalue()


def stop(message: str) -> None:
    print(f"\n✗ {message}")
    sys.exit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", default="http://localhost:8001")
    parser.add_argument("--email", default="demo@plomberie-martin.fr")
    parser.add_argument("--exemples", default=str(Path.home() / "dicto-exemples"))
    args = parser.parse_args()

    client = httpx.Client(base_url=args.api, timeout=120)
    try:
        client.get("/docs")
    except httpx.HTTPError:
        stop(f"L'API ne répond pas sur {args.api}. Lancez-la d'abord (uvicorn app.main:app --port 8001).")

    # 1. Compte : réutilisé s'il existe, sinon créé. L'adresse se confirme avec le code reçu par e-mail
    #    (en développement, il s'affiche dans le terminal de l'API).
    r = client.post("/auth/connexion", data={"username": args.email, "password": MOT_DE_PASSE})
    if r.status_code == 200:
        print(f"✓ Compte existant réutilisé : {args.email}")
    else:
        r = client.post("/auth/inscription", json={"entreprise": PROFIL["nom"], "email": args.email, "mot_de_passe": MOT_DE_PASSE,
                                                   "accepte_conditions": True, "metier": "batiment"})
        if r.status_code != 201:
            stop(f"Création du compte impossible ({r.status_code}) : {r.text}")
        print(f"✓ Compte créé : {args.email}")
    if r.json().get("etape") == "email":
        code = input("Code de confirmation reçu par e-mail (affiché dans le terminal de l'API) : ").strip()
        r = client.post("/auth/email/verifier", json={"token_temporaire": r.json()["token_temporaire"], "code": code})
        if r.status_code != 200:
            stop("Code incorrect. Si le compte existait déjà avec un autre mot de passe, relancez avec --email autre@exemple.fr")
    if r.json().get("etape") != "complet":
        stop(f"Le compte {args.email} a la double authentification. Relancez avec --email autre@exemple.fr")
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    # 2. Mon entreprise + logo
    r = client.put("/entreprise", json={**PROFIL, "email_contact": args.email})
    if r.status_code != 200:
        stop(f"Profil refusé : {r.text}")
    client.post("/entreprise/logo", files={"fichier": ("logo.png", logo(), "image/png")})
    print("✓ Mon entreprise remplie (informations fictives) et logo ajouté")

    # 3. Documents d'exemple
    dossier = Path(args.exemples).expanduser()
    fichiers = sorted(f for f in dossier.glob("*") if f.suffix.lower() in {".pdf", ".xlsx", ".docx", ".csv", ".txt"}) if dossier.is_dir() else []
    if not fichiers:
        print(f"! Aucun document dans {dossier} : ajoutez-les à la main dans « Documents » (ou --exemples DOSSIER).")
    for f in fichiers:
        r = client.post("/documents", files={"fichier": (f.name, f.read_bytes())}, data={"categorie": categorie(f.name)})
        etat = "ajouté" if r.status_code == 201 else ("déjà présent" if r.status_code == 409 else f"refusé ({r.status_code})")
        print(f"  · {f.name} [{categorie(f.name)}] : {etat}")

    # 4. Deux devis
    pret = client.post("/devis", json=DEVIS_PRET)
    a_relire = client.post("/devis", json=DEVIS_A_RELIRE)
    if pret.status_code != 201 or a_relire.status_code != 201:
        stop(f"Création des devis impossible : {pret.text} {a_relire.text}")
    p, a = pret.json(), a_relire.json()
    print(f"✓ Devis {p['numero']} prêt à envoyer : {p['total_ttc']:.2f} € TTC, rien à compléter" if not p["a_completer_avant_envoi"]
          else f"! Devis {p['numero']} : {p['a_completer_avant_envoi']}")
    print(f"✓ Devis {a['numero']} à relire : {a['a_revoir']} lignes à revoir")

    print(f"""
Tout est prêt. Ouvrez http://localhost:3000 et connectez-vous :
  e-mail       : {args.email}
  mot de passe : {MOT_DE_PASSE}
""")


if __name__ == "__main__":
    main()
