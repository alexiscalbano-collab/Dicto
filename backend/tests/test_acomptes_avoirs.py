"""Factures d'acompte, déduction sur la facture, avoirs d'annulation."""
from tests.test_auth import auth, inscrire
from tests.test_pdf_envoi import PROFIL, texte_pdf
from tests.test_tva import L, devis


def acompte(client, token, devis_id, pct):
    return client.post(f"/factures/acompte/{devis_id}", json={"pourcentage": pct}, headers=auth(token))


def facturer(client, token, devis_id):
    return client.post(f"/factures/depuis-devis/{devis_id}", json={}, headers=auth(token))


def avoir(client, token, facture_id, motif="Erreur de montant"):
    return client.post(f"/factures/{facture_id}/avoir", json={"motif": motif}, headers=auth(token))


def pdf(client, token, f) -> str:
    return " ".join(texte_pdf(client.get(f"/factures/{f['id']}/pdf", headers=auth(token)).content).split())


def test_acompte_puis_facture_qui_le_deduit(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000), L("Chaudière", 2000, 5.5)])  # TTC : 1100 + 2110 = 3210
    a = acompte(client, token, d["id"], 30)
    assert a.status_code == 201, a.text
    a = a.json()
    assert a["type"] == "acompte" and a["pourcentage"] == 30
    assert [(l["total_ht"], l["taux_tva"]) for l in a["lignes"]] == [(600.0, 5.5), (300.0, 10.0)]
    assert a["total_ttc"] == 963.0 and a["a_payer"] == 963.0
    t = pdf(client, token, a)
    assert "FACTURE D'ACOMPTE" in t and "Acompte de 30 % sur le devis n° " + d["numero"] in t

    f = facturer(client, token, d["id"]).json()
    assert f["type"] == "facture" and f["total_ttc"] == 3210.0
    assert f["acomptes_deduits"] == [{"numero": a["numero"], "date": a["date_emission"], "ttc": 963.0}]
    assert f["a_payer"] == 2247.0
    t = pdf(client, token, f)
    assert f"Acompte n° {a['numero']}" in t and "Reste à payer 2 247,00 €" in t
    # plus d'acompte une fois facturé
    assert acompte(client, token, d["id"], 10).status_code == 409


def test_acomptes_limites_a_moins_de_100(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    assert acompte(client, token, d["id"], 50).status_code == 201
    assert acompte(client, token, d["id"], 50).status_code == 400
    assert acompte(client, token, d["id"], 0).status_code == 422
    assert acompte(client, token, d["id"], 40).status_code == 201
    etat = client.get(f"/factures/de-devis/{d['id']}", headers=auth(token)).json()
    assert etat["acomptes_pourcentage"] == 90 and etat["acompte_possible"] is True


def test_avoir_annule_une_facture_et_permet_de_refacturer(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    f = facturer(client, token, d["id"]).json()
    assert facturer(client, token, d["id"]).status_code == 409
    r = avoir(client, token, f["id"], "Mauvais client")
    assert r.status_code == 201, r.text
    av = r.json()
    assert av["type"] == "avoir" and av["statut"] == "avoir" and av["total_ttc"] == -1100.0 and av["a_payer"] == 0
    assert av["origine"] == {"id": f["id"], "numero": f["numero"]} and av["motif"] == "Mauvais client"
    origine = client.get(f"/factures/{f['id']}", headers=auth(token)).json()
    assert origine["statut"] == "annulee" and origine["annulee_par"]["numero"] == av["numero"] and origine["a_payer"] == 0
    t = pdf(client, token, av)
    assert "AVOIR" in t and f"Annule la facture n° {f['numero']}" in t and "Mauvais client" in t and "-1 100,00 €" in t
    assert "Date d'échéance" not in t
    # une facture annulée ne s'annule pas deux fois, un avoir ne s'annule pas, aucun des deux ne se paie
    assert avoir(client, token, f["id"]).status_code == 409
    assert avoir(client, token, av["id"]).status_code == 400
    assert client.post(f"/factures/{f['id']}/paiement", json={"payee": True}, headers=auth(token)).status_code == 400
    # le devis peut être refacturé, avec un nouveau numéro
    f2 = facturer(client, token, d["id"]).json()
    assert f2["numero"] not in (f["numero"], av["numero"])
    numeros = [x["numero"][-4:] for x in client.get("/factures", headers=auth(token)).json()]
    assert numeros == ["0003", "0002", "0001"]


def test_acompte_annule_n_est_plus_deduit(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    a = acompte(client, token, d["id"], 30).json()
    avoir(client, token, a["id"])
    f = facturer(client, token, d["id"]).json()
    assert f["acomptes_deduits"] == [] and f["a_payer"] == 1100.0


def test_acompte_deduit_ne_s_annule_pas_avant_la_facture(client):
    token = inscrire(client)
    d = devis(client, token, [L("Pose", 1000)])
    a = acompte(client, token, d["id"], 30).json()
    f = facturer(client, token, d["id"]).json()
    r = avoir(client, token, a["id"])
    assert r.status_code == 409 and f["numero"] in r.json()["detail"]
    avoir(client, token, f["id"])
    assert avoir(client, token, a["id"]).status_code == 201


def test_acompte_refuse_si_devis_incomplet(client):
    token = inscrire(client)
    r = client.post("/devis", json={"titre": "X", "taux_tva": 10, "lignes": [L("Pose", 100)]}, headers=auth(token)).json()
    assert acompte(client, token, r["id"], 30).status_code == 409
    assert PROFIL
