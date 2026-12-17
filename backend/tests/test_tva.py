"""TVA par ligne : taux propre, détail par taux, exonération, franchise, facture."""
from tests.test_auth import auth, inscrire
from tests.test_pdf_envoi import PROFIL, texte_pdf

L = lambda libelle, prix, taux=None, statut="valide": {  # noqa: E731
    "libelle": libelle, "quantite": 1, "unite": "u", "prix_unitaire": prix, "statut": statut,
    **({"taux_tva": taux} if taux is not None else {}),
}


def devis(client, token, lignes, **plus):
    client.put("/entreprise", json=PROFIL, headers=auth(token))
    r = client.post("/devis", json={"titre": "Travaux", "client": "M. Martin", "taux_tva": 10, "lignes": lignes,
                                    "dictee": "", **plus}, headers=auth(token))
    assert r.status_code == 201, r.text
    return r.json()


def test_un_taux_par_ligne_et_le_detail(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000), L("Chaudière", 2000, 5.5), L("Peinture garage", 500, 20)])
    assert [l["taux_tva"] for l in d["lignes"]] == [None, 5.5, 20.0]
    assert [l["taux_applique"] for l in d["lignes"]] == [10.0, 5.5, 20.0]
    assert d["detail_tva"] == [
        {"taux": 5.5, "base_ht": 2000.0, "tva": 110.0},
        {"taux": 10.0, "base_ht": 1000.0, "tva": 100.0},
        {"taux": 20.0, "base_ht": 500.0, "tva": 100.0},
    ]
    assert (d["total_ht"], d["total_tva"], d["total_ttc"]) == (3500.0, 310.0, 3810.0)
    t = " ".join(texte_pdf(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content).split())
    assert "TVA 5,5 % sur 2 000,00 €" in t and "TVA 20 % sur 500,00 €" in t


def test_un_taux_egal_au_defaut_n_est_pas_garde(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 100, 10)])
    assert d["lignes"][0]["taux_tva"] is None
    # changer le taux du devis change ces lignes-là
    r = client.put(f"/devis/{d['id']}", json={**d, "taux_tva": 20, "statut": "brouillon"}, headers=auth(token)).json()
    assert r["lignes"][0]["taux_applique"] == 20.0 and r["total_tva"] == 20.0


def test_ligne_a_zero_exige_une_mention(client):
    token = inscrire(client)
    d = devis(client, token, [L("Formation", 1000, 0), L("Support", 100)])
    assert "Mention d'exonération de TVA (ligne à 0 %)" in d["a_completer_avant_envoi"]
    mention = "Exonération de TVA, article 261-4-4° du CGI"
    r = client.put(f"/devis/{d['id']}", json={**d, "mention_exoneration": mention, "statut": "brouillon"}, headers=auth(token)).json()
    assert r["a_completer_avant_envoi"] == [] and r["total_tva"] == 10.0
    t = " ".join(texte_pdf(client.get(f"/devis/{d['id']}/pdf", headers=auth(token)).content).split())
    assert mention in t


def test_taux_inconnu_refuse(client):
    token = inscrire(client)
    client.put("/entreprise", json=PROFIL, headers=auth(token))
    r = client.post("/devis", json={"titre": "X", "taux_tva": 10, "lignes": [L("Pose", 100, 25)]}, headers=auth(token))
    assert r.status_code == 422
    r = client.post("/devis", json={"titre": "X", "taux_tva": 7, "lignes": []}, headers=auth(token))
    assert r.status_code == 422


def test_franchise_ignore_les_taux(client):
    token = inscrire(client)
    client.put("/entreprise", json={**PROFIL, "franchise_tva": True}, headers=auth(token))
    r = client.post("/devis", json={"titre": "X", "client": "M. M", "taux_tva": 10, "lignes": [L("Pose", 100, 20), L("Truc", 50, 0)]},
                    headers=auth(token)).json()
    assert r["total_tva"] == 0 and r["a_completer_avant_envoi"] == []
    assert {l["taux_applique"] for l in r["lignes"]} == {0.0}


def test_la_facture_garde_les_taux(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000), L("Chaudière", 2000, 5.5)])
    f = client.post(f"/factures/depuis-devis/{d['id']}", json={}, headers=auth(token)).json()
    assert [l["taux_tva"] for l in f["lignes"]] == [10.0, 5.5]
    assert f["detail_tva"] == d["detail_tva"] and f["total_ttc"] == d["total_ttc"]
    t = " ".join(texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content).split())
    assert "TVA 5,5 % sur 2 000,00 €" in t
