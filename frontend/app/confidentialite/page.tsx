import type { Metadata } from "next";

import { Info, PageLegale } from "@/components/PageLegale";
import { EDITEUR, SOUS_TRAITANTS } from "@/lib/legal";

export const metadata: Metadata = { title: "Politique de confidentialité · Dicto" };

export default function Confidentialite() {
  return (
    <PageLegale titre="Politique de confidentialité">
      <p>
        <strong>En bref :</strong> vos données servent uniquement à faire fonctionner Dicto pour vous. Elles ne servent jamais à
        entraîner une intelligence artificielle, ne sont ni vendues ni partagées avec d&apos;autres clients, et restent en
        France ou dans l&apos;Union européenne.
      </p>

      <h2>Qui est responsable ?</h2>
      <p>
        {EDITEUR.nom}, éditeur de Dicto (coordonnées dans les <a href="/mentions-legales">mentions légales</a>), pour les
        données de votre compte. Pour les informations que vous enregistrez sur vos propres clients (nom, adresse, prestation…),
        c&apos;est vous le responsable et Dicto votre sous-traitant : voir le{" "}
        <a href="/sous-traitance">contrat de sous-traitance des données</a>.
      </p>

      <h2>Quelles données, et pourquoi ?</h2>
      <ul>
        <li>
          <strong>Compte</strong> : e-mail, nom de l&apos;entreprise, mot de passe (enregistré sous forme d&apos;empreinte
          Argon2, jamais en clair), date d&apos;acceptation des conditions. But : vous donner accès au service (exécution du
          contrat).
        </li>
        <li>
          <strong>Profil de l&apos;entreprise</strong> : SIRET, adresse, logo, assurance, mentions imprimées sur vos devis. But :
          produire des devis conformes (exécution du contrat).
        </li>
        <li>
          <strong>Vos contenus</strong> : documents, devis, questions à l&apos;assistant. But : faire vos devis à vos prix
          (exécution du contrat).
        </li>
        <li>
          <strong>Dictée</strong> : l&apos;enregistrement est transcrit puis effacé aussitôt ; il n&apos;est jamais conservé. Le
          texte n&apos;est gardé que dans le devis que vous enregistrez.
        </li>
        <li>
          <strong>Sécurité</strong> : appareils connectés (navigateur, adresse IP, date), codes de vérification (empreinte
          seulement, 10 minutes), journaux techniques. But : protéger votre compte et le service (intérêt légitime).
        </li>
        <li>
          <strong>Connexion Google</strong>, si vous la choisissez : identifiant du compte Google, e-mail et nom. Dicto ne
          demande aucun accès à vos mails, fichiers ou contacts.
        </li>
      </ul>

      <p>
        Les données du compte (e-mail, mot de passe ou connexion Google) sont nécessaires : sans elles, Dicto ne peut pas
        fonctionner. Les autres informations sont facultatives, mais certaines sont exigées par la loi sur vos devis (SIRET,
        assurance…).
      </p>

      <h2>L&apos;intelligence artificielle</h2>
      <p>
        La recherche dans vos documents se fait sur notre serveur. Pour la transcription de la dictée et la rédaction du
        brouillon, les extraits nécessaires sont envoyés à notre prestataire d&apos;IA (voir ci-dessous), par une API dont les
        conditions interdisent d&apos;utiliser vos données pour entraîner ses modèles. Le prestataire peut les garder au plus
        30 jours pour détecter les abus, sauf si l&apos;option « sans conservation » est activée.
      </p>
      <p>
        Comparaison des prix fournisseurs sur internet (seulement si vous la demandez) : seule la désignation des articles
        (« receveur de douche 120×90 ») et le nom de vos fournisseurs sont envoyés pour la recherche, jamais votre client ni
        votre devis, sans conservation chez le prestataire. Les prix relevés sont des prix publics, gardés 24 heures pour
        éviter de refaire la même recherche.
      </p>
      <p>
        L&apos;IA propose un brouillon : aucune décision n&apos;est prise automatiquement à votre place. Vous relisez, modifiez
        et validez chaque devis.
      </p>

      <h2>Qui reçoit vos données ?</h2>
      <p>Uniquement les prestataires nécessaires au service, liés par contrat et tenus à la confidentialité :</p>
      <ul>
        {SOUS_TRAITANTS.map((s) => (
          <li key={s.nom}>
            <strong>{s.nom}</strong> ({s.lieu}) : {s.role}.
          </li>
        ))}
      </ul>
      <p>Aucune donnée n&apos;est vendue, louée ou utilisée à des fins publicitaires.</p>

      <h2>Combien de temps ?</h2>
      <ul>
        <li>Tant que votre compte est ouvert.</li>
        <li>
          À la suppression du compte : effacement immédiat de la base et des documents, puis disparition des sauvegardes sous
          14 jours.
        </li>
        <li>Codes de vérification : 10 minutes ; liens de réinitialisation du mot de passe : 30 minutes.</li>
        <li>Journaux techniques : quelques semaines au plus.</li>
        <li>Factures, quand l&apos;abonnement sera payant : 10 ans, comme l&apos;exige la loi.</li>
      </ul>

      <h2>Sécurité</h2>
      <p>
        Connexion chiffrée (https), mots de passe hachés, données sensibles chiffrées en base, double authentification,
        cloisonnement strict entre entreprises, sauvegardes quotidiennes, serveur en France.
      </p>

      <h2>Cookies</h2>
      <p>
        Dicto n&apos;utilise que des cookies indispensables : la session de connexion (« dicto_session ») et, pendant une
        connexion avec Google, un cookie temporaire de 10 minutes (« dicto_sso »). Ni publicité, ni mesure d&apos;audience :
        aucun consentement n&apos;est donc demandé.
      </p>

      <h2>Vos droits</h2>
      <p>
        Vous pouvez accéder à vos données, les corriger, les effacer, les récupérer dans un format lisible (bouton
        « Télécharger mes données » dans Sécurité), vous opposer à un traitement ou en demander la limitation. Écrivez à{" "}
        <Info v={EDITEUR.email} /> : réponse sous un mois. Vous pouvez aussi définir des directives sur le sort de vos données
        après votre décès. En cas de désaccord, vous pouvez saisir la CNIL (
        <a href="https://www.cnil.fr/fr/plaintes">www.cnil.fr</a>).
      </p>
    </PageLegale>
  );
}
