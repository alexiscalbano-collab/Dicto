import { readFileSync } from "node:fs";

import { expect, test, type Page } from "@playwright/test";

import { JOURNAL_API } from "../playwright.config";

const MDP = "MotDePasseSolide2026";
const PROFIL = {
  nom: "Plomberie Test",
  forme_juridique: "EI",
  adresse: "12 rue des Artisans",
  code_postal: "31140",
  ville: "Montberon",
  siret: "73282932000074",
  tva_intracom: "FR44732829320",
  assurance_nom: "MAAF Pro",
  assurance_zone: "France métropolitaine",
  mediateur_nom: "CM2C",
};

/** Attend que React ait pris la main : avant, un clic enverrait le formulaire sans JavaScript. */
async function pret(page: Page) {
  await expect(page.locator("html[data-pret='1']")).toHaveCount(1);
}

async function aller(page: Page, chemin: string) {
  await page.goto(chemin);
  await pret(page);
}

let compteur = 0;
const nouvelEmail = () => `artisan${Date.now()}${compteur++}@exemple.fr`;

/** Code de confirmation reçu par e-mail : en mode dev, l'API l'écrit dans son journal. */
async function codeRecu(email: string): Promise<string> {
  let code = "";
  await expect(async () => {
    const blocs = readFileSync(JOURNAL_API, "utf8").split("===== E-MAIL").filter((b) => b.includes(`À : ${email}\n`));
    code = blocs.at(-1)?.match(/Votre code Dicto : (\d{6})/)?.[1] ?? "";
    expect(code).not.toBe("");
  }).toPass();
  return code;
}

/** Après « Créer mon compte » : saisit le code reçu pour activer le compte. */
async function confirmerAdresse(page: Page, email: string) {
  await expect(page.getByRole("heading", { name: "Confirmez votre adresse" })).toBeVisible();
  await page.getByLabel(/code/i).fill(await codeRecu(email));
  await page.getByRole("button", { name: "Confirmer" }).click();
}

async function inscrire(page: Page, email = nouvelEmail(), activite = "Bâtiment et artisanat") {
  await aller(page, "/inscription");
  await page.getByLabel("Nom de l'entreprise").fill(PROFIL.nom);
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(MDP);
  await page.getByLabel("Confirmer le mot de passe").fill(MDP);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await confirmerAdresse(page, email);
  // Première connexion : le métier se choisit avant tout le reste
  await expect(page.getByRole("heading", { name: "Quel est votre métier ?" })).toBeVisible();
  await pret(page);
  await expect(page.getByRole("button", { name: "Continuer" })).toBeDisabled();
  await page.getByText(activite, { exact: true }).click();
  await page.getByRole("button", { name: "Continuer" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
  return email;
}

test("une page protégée renvoie vers la connexion", async ({ page }) => {
  await aller(page, "/devis");
  await expect(page).toHaveURL(/\/connexion$/);
});

test("inscription : les conditions générales sont obligatoires", async ({ page }) => {
  await aller(page, "/inscription");
  await page.getByLabel("Nom de l'entreprise").fill(PROFIL.nom);
  await page.getByLabel("Adresse e-mail").fill(nouvelEmail());
  await page.getByLabel("Mot de passe", { exact: true }).fill(MDP);
  await page.getByLabel("Confirmer le mot de passe").fill(MDP);
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page).toHaveURL(/\/inscription$/); // la case non cochée bloque l'envoi
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Confirmez votre adresse" })).toBeVisible();
});

test("mot de passe oublié, du lien reçu jusqu'à la connexion", async ({ page, context }) => {
  const email = await inscrire(page);
  await context.clearCookies();
  await aller(page, "/connexion");
  await page.getByRole("link", { name: "Mot de passe oublié ?" }).click();
  await expect(page).toHaveURL(/\/mot-de-passe-oublie$/);
  await pret(page);
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByRole("button", { name: "Recevoir le lien" }).click();
  // Si l'API refuse, son message s'affiche dans l'alerte : le test échoue en le montrant
  const erreur = page.locator("p[role='alert']");
  await expect(page.getByText("Si un compte existe").or(erreur)).toBeVisible();
  await expect(erreur).toHaveCount(0);

  let lien = "";
  await expect(async () => {
    const liens = readFileSync(JOURNAL_API, "utf8").match(/http:\/\/localhost:3000\/reinitialisation#jeton=\S+/g) ?? [];
    lien = liens.at(-1) ?? "";
    expect(lien).not.toBe("");
  }).toPass();

  await page.goto("about:blank");
  await aller(page, lien);
  await expect(page).toHaveURL(/\/reinitialisation$/); // le jeton disparaît de la barre d'adresse
  await page.getByLabel("Nouveau mot de passe").fill("UnNouveauMotDePasse2026");
  await page.getByLabel("Confirmer").fill("UnNouveauMotDePasse2026");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Mot de passe changé")).toBeVisible();

  await page.getByRole("link", { name: "Se connecter" }).click();
  await expect(page).toHaveURL(/\/connexion$/);
  await pret(page);
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill("UnNouveauMotDePasse2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
});

test("démarrage guidé : documents d'exemple en un clic", async ({ page }) => {
  await inscrire(page);
  await aller(page, "/");
  const carte = page.getByRole("region", { name: "Bien démarrer" });
  await expect(carte).toBeVisible();
  await expect(carte.getByText("0 étape sur 3")).toBeVisible();
  await carte.getByRole("button", { name: "Charger des documents d'exemple" }).click();
  await expect(carte.getByText("1 étape sur 3")).toBeVisible();
  await aller(page, "/documents");
  await expect(page.getByText("Exemple – Tarifs plomberie et salle de bain.csv")).toBeVisible();
  await page.getByRole("button", { name: "Retirer les exemples" }).click();
  await expect(page.getByRole("button", { name: "Charger des documents d'exemple" })).toBeVisible();
  await aller(page, "/");
  await page.getByRole("button", { name: "Masquer le démarrage guidé" }).click();
  await expect(carte).toHaveCount(0);
});

test("pages légales accessibles sans compte", async ({ page }) => {
  for (const [chemin, titre] of [
    ["/mentions-legales", "Mentions légales"],
    ["/conditions", "Conditions générales"],
    ["/confidentialite", "Politique de confidentialité"],
    ["/sous-traitance", "Contrat de sous-traitance des données"],
  ]) {
    await aller(page, chemin);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(titre);
  }
});

test("langue de l'interface : choix sur la page de connexion, gardé ensuite", async ({ page }) => {
  await aller(page, "/connexion");
  await page.getByRole("combobox").first().selectOption("en");
  await expect(page.getByRole("heading", { name: "Sign in to Dicto" })).toBeVisible();
  await expect(page.getByLabel("Email address")).toBeVisible();
  await page.reload();
  await pret(page);
  await expect(page.getByRole("heading", { name: "Sign in to Dicto" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("combobox").first().selectOption("fr");
  await expect(page.getByRole("heading", { name: "Connexion à Dicto" })).toBeVisible();
});

test("langue du client : devis bilingue", async ({ page }) => {
  await inscrire(page);
  expect((await page.request.put("/api/entreprise", { data: PROFIL })).ok()).toBeTruthy();
  const reponse = await page.request.post("/api/devis", {
    data: {
      titre: "Douche à l'italienne", client: "Mr Smith", adresse: "Balma", taux_tva: 10, dictee: "", suggestions: [],
      lignes: [{ libelle: "Pose", quantite: 1, unite: "forfait", prix_unitaire: 600, statut: "valide" }],
    },
  });
  const devis = await reponse.json();
  await aller(page, `/devis/${devis.id}`);
  await page.getByLabel("Langue du client").selectOption("en");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText("Devis enregistré.")).toBeVisible();
  // Pas d'IA dans la CI : les lignes restent en français seul, et l'écran le dit
  await expect(page.getByText("Traduction incomplète")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Langue du client")).toHaveValue("en");
  const pdf = await page.request.get(`/api/devis/${devis.id}/pdf?apercu=true`);
  expect(pdf.ok()).toBeTruthy();
});

test("devis → facture → payée", async ({ page }) => {
  await inscrire(page);
  // Le devis est créé par l'API (la dictée et l'IA ne tournent pas dans la CI)
  expect((await page.request.put("/api/entreprise", { data: PROFIL })).ok()).toBeTruthy();
  const reponse = await page.request.post("/api/devis", {
    data: {
      titre: "Douche à l'italienne",
      client: "M. Martin",
      adresse: "Balma",
      taux_tva: 10,
      dictee: "",
      suggestions: [],
      lignes: [
        { libelle: "Receveur extra-plat", quantite: 1, unite: "u", prix_unitaire: 389, statut: "valide" },
        { libelle: "Pose", quantite: 1, unite: "forfait", prix_unitaire: 600, statut: "valide" },
      ],
    },
  });
  const devis = await reponse.json();

  await aller(page, `/devis/${devis.id}`);
  await page.getByRole("button", { name: "Créer la facture" }).click();
  await page.locator("form").getByRole("button", { name: "Créer la facture" }).click();
  await expect(page).toHaveURL(/\/factures\/[0-9a-f-]+$/);
  await expect(page.getByRole("heading", { name: /Facture F-\d{4}-0001/ })).toBeVisible();
  await expect(page.getByText("Facture électronique", { exact: true })).toBeVisible(); // Factur-X joint
  await expect(page.getByText("1 087,90 €", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Marquer comme payée" }).click();
  await expect(page.getByText(/Payée le/)).toBeVisible();
  const pdf = await page.request.get(page.url().replace("/factures/", "/api/factures/") + "/pdf");
  expect(pdf.headers()["content-type"]).toBe("application/pdf");

  await aller(page, "/factures");
  await expect(page.getByText("Payée", { exact: true })).toBeVisible();
});

test("le client accepte le devis en ligne, sans compte", async ({ page, browser }) => {
  await inscrire(page);
  expect((await page.request.put("/api/entreprise", { data: PROFIL })).ok()).toBeTruthy();
  const devis = await (
    await page.request.post("/api/devis", {
      data: {
        titre: "Remplacement chauffe-eau",
        client: "Mme Durand",
        taux_tva: 10,
        dictee: "",
        lignes: [{ libelle: "Chauffe-eau 200 L posé", quantite: 1, unite: "u", prix_unitaire: 1000, statut: "valide" }],
      },
    })
  ).json();
  const { url } = await (await page.request.post(`/api/devis/${devis.id}/lien`)).json();

  const client = await browser.newContext({ locale: "fr-FR", serviceWorkers: "block" });
  const vue = await client.newPage();
  await aller(vue, url);
  await expect(vue.getByRole("heading", { name: /Remplacement chauffe-eau/ })).toBeVisible();
  await expect(vue.getByText("Total TTC : 1 100,00 €")).toBeVisible();
  await vue.getByLabel("Votre nom et prénom").fill("Claire Durand");
  await vue.getByRole("checkbox").check();
  await vue.getByRole("button", { name: "Accepter le devis" }).click();
  await expect(vue.getByText(/Devis accepté le .* par Claire Durand/)).toBeVisible();
  await client.close();

  await aller(page, `/devis/${devis.id}`);
  await expect(page.getByText("Accepté en ligne")).toBeVisible();
});

test("un cabinet comptable voit des textes de son métier", async ({ page }) => {
  await inscrire(page, nouvelEmail(), "Comptabilité");
  await expect(page.getByText("Décrivez la mission à l'oral")).toBeVisible();
  await aller(page, "/dictee");
  await expect(page.getByLabel("Description de la mission")).toHaveAttribute("placeholder", /tenue comptable/);
  await page.getByLabel("Description de la mission").fill("Pour la SARL Dupont : tenue comptable");
  await expect(page.getByText("Les quantités")).toBeVisible();
  await expect(page.getByText("Les dimensions")).toHaveCount(0);
  await aller(page, "/entreprise");
  await expect(page.getByLabel("Votre activité")).toHaveValue("comptabilite");
  await expect(page.getByText("Gestion des déchets du chantier")).toHaveCount(0);
});

test("prix fournisseurs : promo trouvée dans les tarifs, prix repris avec le coefficient", async ({ page }) => {
  await inscrire(page);
  expect((await page.request.put("/api/entreprise", { data: PROFIL })).ok()).toBeTruthy();
  expect((await page.request.post("/api/demarrage/exemples")).ok()).toBeTruthy();
  expect((await page.request.put("/api/prix-fournisseurs", { data: { fournisseurs: [], coef_marge: 1.3 } })).ok()).toBeTruthy();
  const reponse = await page.request.post("/api/devis", {
    data: {
      titre: "Douche", client: "M. Martin", taux_tva: 10, dictee: "", suggestions: [],
      lignes: [
        { libelle: "Receveur de douche extra-plat 120x90", quantite: 1, unite: "u", prix_unitaire: 389, statut: "valide" },
        { libelle: "Pose receveur", quantite: 1, unite: "forfait", prix_unitaire: 150, statut: "valide" },
      ],
    },
  });
  const devis = await reponse.json();
  await aller(page, `/devis/${devis.id}`);
  const zone = page.getByRole("region", { name: "Prix fournisseurs" });
  await zone.getByRole("button", { name: "Comparer les prix" }).click();
  await expect(zone.getByText(/Promo −14 %/)).toBeVisible();
  await expect(zone.getByText("Pose receveur")).toHaveCount(0);
  await zone.getByRole("button", { name: /Utiliser : 297,70/ }).click();
  await expect(page.getByText("Prix fournisseur repris dans le devis.")).toBeVisible();
  await expect(page.getByText(/Achat 229,00 € HT chez Sanitaire Sud/)).toBeVisible();
});

test("première connexion : métier « Autre » avec précision, retrouvé dans Mon entreprise", async ({ page }) => {
  await aller(page, "/inscription");
  const email = nouvelEmail();
  await page.getByLabel("Nom de l'entreprise").fill("Jardins Martin");
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(MDP);
  await page.getByLabel("Confirmer le mot de passe").fill(MDP);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await confirmerAdresse(page, email);
  await expect(page.getByRole("heading", { name: "Quel est votre métier ?" })).toBeVisible();
  await pret(page);
  // Tant que le métier n'est pas choisi, les autres pages ramènent ici
  await aller(page, "/devis");
  await expect(page.getByRole("heading", { name: "Quel est votre métier ?" })).toBeVisible();
  await pret(page);
  await page.getByText("Autre activité", { exact: true }).click();
  await page.getByLabel("Précisez votre activité (facultatif)").fill("Paysagiste");
  await page.getByRole("button", { name: "Continuer" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
  await aller(page, "/entreprise");
  await expect(page.getByLabel("Votre activité", { exact: true })).toHaveValue("autre");
  await expect(page.getByLabel("Précisez votre activité")).toHaveValue("Paysagiste");
  await aller(page, "/metier"); // déjà choisi : retour à l'accueil
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
});
