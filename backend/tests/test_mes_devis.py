"""Devis enregistrés : création, numérotation, modification, totaux recalculés, isolation entre entreprises."""
from tests.test_auth import auth, inscrire
from tests.test_documents import envoyer, pdf

EXTRAIT = "REC-120 Receveur extra-plat 120x90 blanc u 389,00 €"


def brouillon(**surcharges) -> dict:
    d = {
        "titre": "Salle de bain – douche à l'italienne",
        "client": "M. Martin",
        "adresse": "Balma",
        "dictee": "Salle de bain chez M. Martin à Balma, receveur 120 par 90.",
        "taux_tva": 10,
        "lignes": [
            {"libelle": "Receveur extra-plat 120x90 (REC-120)", "quantite": 1, "unite": "u", "prix_unitaire": 389,
             "statut": "ok", "source": {"nom": "catalogue.pdf", "extrait": EXTRAIT}},
            {"libelle": "Pose receveur", "quantite": 1, "unite": "forfait", "prix_unitaire": 150, "statut": "valide"},
            {"libelle": "Faïence murale", "quantite": 6, "unite": "m²", "prix_unitaire": 42.5, "statut": "a_verifier",
             "remarque": "Non cité dans la dictée : à confirmer."},
            {"libelle": "Mitigeur thermostatique", "quantite": 1, "unite": "u", "prix_unitaire": 0, "statut": "a_completer"},
        ],
        "suggestions": [{"libelle": "Kit étanchéité SPEC", "raison": "Présent dans « Devis Durand »"}],
    }
    d.update(surcharges)
    return d


def creer(client, token, **surcharges):
    r = client.post("/devis", json=brouillon(**surcharges), headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()


def test_creation_numero_et_totaux(client):
    token = inscrire(client)
    d = creer(client, token)
    assert d["numero"].startswith("D-") and d["numero"].endswith("-001")
    assert d["statut"] == "brouillon" and d["client"] == "M. Martin" and d["adresse"] == "Balma"
    assert [l["statut"] for l in d["lignes"]] == ["ok", "valide", "a_verifier", "a_completer"]
    # Total : seulement le vérifié et le validé (389 + 150) ; la faïence (6 × 42,50) est à part
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == (539.0, 53.9, 592.9)
    assert d["total_a_verifier"] == 255.0 and d["a_revoir"] == 2
    assert d["suggestions"][0]["libelle"] == "Kit étanchéité SPEC"
    assert d["lignes"][0]["source"]["extrait"] == EXTRAIT
    assert creer(client, token)["numero"].endswith("-002")


def test_liste_et_fiche(client):
    token = inscrire(client)
    premier = creer(client, token, titre="Premier")
    second = creer(client, token, titre="Second")
    liste = client.get("/devis", headers=auth(token)).json()
    assert [d["titre"] for d in liste] == ["Second", "Premier"]
    assert liste[0]["total_ttc"] == 592.9 and "lignes" not in liste[0]
    fiche = client.get(f"/devis/{premier['id']}", headers=auth(token)).json()
    assert fiche["titre"] == "Premier" and len(fiche["lignes"]) == 4


def test_modification_valider_corriger_ajouter(client):
    token = inscrire(client)
    d = creer(client, token)
    lignes = d["lignes"]
    lignes[2]["statut"] = "valide"  # l'artisan valide la faïence
    lignes[3]["prix_unitaire"] = 210  # et saisit le prix du mitigeur
    lignes[0]["prix_unitaire"] = 399  # change le prix du receveur : il n'est plus « vérifié » mais « validé »
    lignes.append({"libelle": "Pose paroi", "quantite": 1, "unite": "forfait", "prix_unitaire": 120})
    del lignes[1]  # supprime la pose du receveur
    modif = {**d, "lignes": lignes, "taux_tva": 20, "statut": "envoye", "client": "M. et Mme Martin"}
    r = client.put(f"/devis/{d['id']}", json=modif, headers=auth(token))
    assert r.status_code == 200, r.text
    m = r.json()
    assert [(l["libelle"][:8], l["statut"]) for l in m["lignes"]] == [
        ("Receveur", "valide"), ("Faïence ", "valide"), ("Mitigeur", "valide"), ("Pose par", "valide"),
    ]
    # 399 + 255 + 210 + 120 = 984 HT, TVA 20 %
    assert (m["total_ht"], m["total_tva"], m["total_ttc"], m["a_revoir"]) == (984.0, 196.8, 1180.8, 0)
    assert m["statut"] == "envoye" and m["client"] == "M. et Mme Martin" and m["numero"] == d["numero"]
    assert m["lignes"][1]["remarque"] is None


def test_le_serveur_ne_croit_pas_le_navigateur(client):
    token = inscrire(client)
    d = creer(client, token, lignes=[
        # « ok » sans source : on ne peut pas le prétendre vérifié
        {"libelle": "Receveur", "quantite": 1, "unite": "u", "prix_unitaire": 389, "statut": "ok"},
        # « ok » mais un prix qui n'est pas dans l'extrait
        {"libelle": "Receveur bis", "quantite": 1, "unite": "u", "prix_unitaire": 300, "statut": "ok",
         "source": {"nom": "catalogue.pdf", "extrait": EXTRAIT}},
        # « valide » à 0 € : c'est à compléter
        {"libelle": "Main d'oeuvre", "quantite": 3, "unite": "h", "prix_unitaire": 0, "statut": "valide"},
    ])
    assert [l["statut"] for l in d["lignes"]] == ["valide", "valide", "a_completer"]
    # Arrondis en centimes : 3 × 33,33 = 99,99 ; TVA 5,5 % = 5,50
    d2 = creer(client, token, taux_tva=5.5, lignes=[
        {"libelle": "Joint", "quantite": 3, "unite": "u", "prix_unitaire": 33.333, "statut": "valide"}])
    assert (d2["total_ht"], d2["total_tva"], d2["total_ttc"]) == (99.99, 5.5, 105.49)


def test_validation_des_donnees(client):
    token = inscrire(client)
    mauvais = [
        brouillon(taux_tva=7),
        brouillon(lignes=[{"libelle": "x", "quantite": 0, "unite": "u", "prix_unitaire": 1}]),
        brouillon(lignes=[{"libelle": "x", "quantite": 1, "unite": "u", "prix_unitaire": -5}]),
        brouillon(lignes=[{"libelle": "", "quantite": 1, "unite": "u", "prix_unitaire": 1}]),
        brouillon(lignes=[{"libelle": "x", "quantite": 1, "unite": "u", "prix_unitaire": 1}] * 101),
    ]
    for corps in mauvais:
        assert client.post("/devis", json=corps, headers=auth(token)).status_code == 422


def test_source_d_une_autre_entreprise_ignoree(client):
    autre = inscrire(client, email="autre@exemple.fr")
    doc_autre = envoyer(client, autre, "secret.pdf", pdf(("Prix secrets 999",))).json()
    client.cookies.clear()
    token = inscrire(client)
    d = creer(client, token, lignes=[
        {"libelle": "Receveur", "quantite": 1, "unite": "u", "prix_unitaire": 389, "statut": "ok",
         "source": {"document_id": doc_autre["id"], "nom": "catalogue.pdf", "extrait": EXTRAIT}}])
    assert d["lignes"][0]["source"]["document_id"] is None


def test_isolation_et_suppression(client):
    token_a = inscrire(client, email="a@exemple.fr")
    d = creer(client, token_a)
    client.cookies.clear()
    token_b = inscrire(client, email="b@exemple.fr")
    assert client.get("/devis", headers=auth(token_b)).json() == []
    for methode in ("get", "delete"):
        assert getattr(client, methode)(f"/devis/{d['id']}", headers=auth(token_b)).status_code == 404
    assert client.put(f"/devis/{d['id']}", json={**brouillon(), "statut": "brouillon"}, headers=auth(token_b)).status_code == 404
    # numérotation propre à chaque entreprise
    assert creer(client, token_b)["numero"].endswith("-001")

    client.cookies.clear()
    assert client.delete(f"/devis/{d['id']}", headers=auth(token_a)).status_code == 204
    assert client.get(f"/devis/{d['id']}", headers=auth(token_a)).status_code == 404
    assert client.get("/devis/pas-un-uuid", headers=auth(token_a)).status_code in (404, 405)


def test_export_rgpd_contient_les_devis(client):
    token = inscrire(client)
    creer(client, token)
    export = client.get("/compte/export", headers=auth(token)).json()
    assert export["devis"][0]["client"] == "M. Martin" and len(export["devis"][0]["lignes"]) == 4
    # le profil complet de l'entreprise, et des dates toutes en UTC explicite
    assert {"siret", "adresse", "assurance_nom", "conditions_paiement", "logo"} <= set(export["entreprise"])
    dates = [export["exporte_le"], export["entreprise"]["creee_le"], export["devis"][0]["created_at"],
             export["devis"][0]["updated_at"], export["utilisateurs"][0]["cree_le"]]
    assert all(d.endswith("+00:00") for d in dates)


def test_connexion_requise(client):
    assert client.get("/devis").status_code == 401
    assert client.post("/devis", json=brouillon()).status_code == 401
