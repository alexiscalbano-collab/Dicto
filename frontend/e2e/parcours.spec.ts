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
  assurance_nom: "MAAF Pro",
  assurance_zone: "France métropolitaine",
  mediateur_nom: "CM2C",
};

let compteur = 0;
const nouvelEmail = () => `artisan${Date.now()}${compteur++}@exemple.fr`;

async function inscrire(page: Page, email = nouvelEmail(), activite = "Bâtiment et artisanat") {
  await page.goto("/inscription");
  await page.getByLabel("Nom de l'entreprise").fill(PROFIL.nom);
  await page.getByLabel("Votre activité").selectOption({ label: activite });
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(MDP);
  await page.getByLabel("Confirmer le mot de passe").fill(MDP);
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
  return email;
}

test("une page protégée renvoie vers la connexion", async ({ page }) => {
  await page.goto("/devis");
  await expect(page).toHaveURL(/\/connexion$/);
});

test("inscription : les conditions générales sont obligatoires", async ({ page }) => {
  await page.goto("/inscription");
  await page.getByLabel("Nom de l'entreprise").fill(PROFIL.nom);
  await page.getByLabel("Votre activité").selectOption("autre");
  await page.getByLabel("Adresse e-mail").fill(nouvelEmail());
  await page.getByLabel("Mot de passe", { exact: true }).fill(MDP);
  await page.getByLabel("Confirmer le mot de passe").fill(MDP);
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page).toHaveURL(/\/inscription$/); // la case non cochée bloque l'envoi
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Créer mon compte" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
});

test("mot de passe oublié, du lien reçu jusqu'à la connexion", async ({ page, context }) => {
  const email = await inscrire(page);
  await context.clearCookies();
  await page.goto("/connexion");
  await page.getByRole("link", { name: "Mot de passe oublié ?" }).click();
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByRole("button", { name: "Recevoir le lien" }).click();
  await expect(page.getByText("Si un compte existe")).toBeVisible();

  let lien = "";
  await expect(async () => {
    const liens = readFileSync(JOURNAL_API, "utf8").match(/http:\/\/localhost:3000\/reinitialisation#jeton=\S+/g) ?? [];
    lien = liens.at(-1) ?? "";
    expect(lien).not.toBe("");
  }).toPass();

  await page.goto("about:blank");
  await page.goto(lien);
  await expect(page).toHaveURL(/\/reinitialisation$/); // le jeton disparaît de la barre d'adresse
  await page.getByLabel("Nouveau mot de passe").fill("UnNouveauMotDePasse2026");
  await page.getByLabel("Confirmer").fill("UnNouveauMotDePasse2026");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Mot de passe changé")).toBeVisible();

  await page.getByRole("link", { name: "Se connecter" }).click();
  await page.getByLabel("Adresse e-mail").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill("UnNouveauMotDePasse2026");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.getByText("Que voulez-vous faire ?")).toBeVisible();
});

test("pages légales accessibles sans compte", async ({ page }) => {
  for (const [chemin, titre] of [
    ["/mentions-legales", "Mentions légales"],
    ["/conditions", "Conditions générales"],
    ["/confidentialite", "Politique de confidentialité"],
    ["/sous-traitance", "Contrat de sous-traitance des données"],
  ]) {
    await page.goto(chemin);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(titre);
  }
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

  await page.goto(`/devis/${devis.id}`);
  await page.getByRole("button", { name: "Créer la facture" }).click();
  await page.locator("form").getByRole("button", { name: "Créer la facture" }).click();
  await expect(page).toHaveURL(/\/factures\/[0-9a-f-]+$/);
  await expect(page.getByRole("heading", { name: /Facture F-\d{4}-0001/ })).toBeVisible();
  await expect(page.getByText("1 087,90 €")).toBeVisible();

  await page.getByRole("button", { name: "Marquer comme payée" }).click();
  await expect(page.getByText(/Payée le/)).toBeVisible();
  const pdf = await page.request.get(page.url().replace("/factures/", "/api/factures/") + "/pdf");
  expect(pdf.headers()["content-type"]).toBe("application/pdf");

  await page.goto("/factures");
  await expect(page.getByText("Payée", { exact: true })).toBeVisible();
});

test("un cabinet comptable voit des textes de son métier", async ({ page }) => {
  await inscrire(page, nouvelEmail(), "Expertise comptable, gestion, paie");
  await expect(page.getByText("Décrivez la mission à l'oral")).toBeVisible();
  await page.goto("/dictee");
  await expect(page.getByLabel("Description de la mission")).toHaveAttribute("placeholder", /tenue comptable/);
  await page.getByLabel("Description de la mission").fill("Pour la SARL Dupont : tenue comptable");
  await expect(page.getByText("Les quantités")).toBeVisible();
  await expect(page.getByText("Les dimensions")).toHaveCount(0);
  await page.goto("/entreprise");
  await expect(page.getByLabel("Votre activité")).toHaveValue("comptabilite");
  await expect(page.getByText("Gestion des déchets du chantier")).toHaveCount(0);
});
