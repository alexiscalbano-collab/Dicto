import type { Metadata } from "next";

import { Info, PageLegale } from "@/components/PageLegale";
import { EDITEUR, SOUS_TRAITANTS } from "@/lib/legal";

export const metadata: Metadata = { title: "Contrat de sous-traitance des données · Dicto" };

export default function SousTraitance() {
  return (
    <PageLegale titre="Contrat de sous-traitance des données">
      <p>
        Ce contrat, prévu par l&apos;article 28 du RGPD, fait partie des <a href="/conditions">conditions générales</a>. Il
        s&apos;applique aux données personnelles que le client (« le responsable de traitement ») enregistre dans Dicto au
        sujet de ses propres clients et contacts, et que {EDITEUR.nom} (« le sous-traitant ») traite pour son compte.
      </p>

      <h2>1. Description du traitement</h2>
      <ul>
        <li>
          <strong>Objet et finalité</strong> : préparer, enregistrer, imprimer et envoyer les devis du client ; rechercher dans
          ses documents.
        </li>
        <li>
          <strong>Nature des opérations</strong> : stockage, consultation, transcription de la dictée, rédaction assistée,
          envoi d&apos;e-mails à la demande du client, sauvegarde, suppression.
        </li>
        <li>
          <strong>Personnes concernées</strong> : clients et prospects du client, ses employés utilisateurs de Dicto.
        </li>
        <li>
          <strong>Données</strong> : nom, adresse, e-mail, téléphone, description et adresse de la prestation, montants des devis,
          et toute donnée contenue dans les documents déposés. Le client s&apos;engage à ne pas déposer de données sensibles
          (santé, opinions, etc.) sans nécessité.
        </li>
        <li>
          <strong>Durée</strong> : celle de l&apos;utilisation du service par le client.
        </li>
      </ul>

      <h2>2. Engagements du sous-traitant</h2>
      <ul>
        <li>Traiter les données uniquement pour fournir le service, selon les instructions du client ; l&apos;avertir si une instruction lui paraît contraire au RGPD.</li>
        <li>Ne jamais utiliser les données pour entraîner un modèle d&apos;intelligence artificielle, ni pour son propre compte.</li>
        <li>Garantir la confidentialité : seules les personnes qui en ont besoin y accèdent, tenues au secret.</li>
        <li>
          Assurer la sécurité (article 32 du RGPD) : chiffrement des échanges, données sensibles chiffrées en base, mots de passe
          hachés, double authentification, cloisonnement entre clients, sauvegardes quotidiennes, mises à jour de sécurité.
        </li>
        <li>
          Aider le client à répondre aux demandes des personnes concernées (accès, rectification, effacement, portabilité), et
          lui fournir pour cela l&apos;export de ses données.
        </li>
        <li>
          Notifier au client toute violation de données dans un délai maximal de 48 heures après en avoir pris connaissance,
          avec les informations utiles pour sa propre notification à la CNIL.
        </li>
        <li>Aider le client, sur demande, pour une analyse d&apos;impact ou une consultation de la CNIL.</li>
        <li>
          Mettre à disposition les informations nécessaires pour démontrer le respect de ce contrat, et permettre un audit
          raisonnable, à la charge du client, avec un préavis de 30 jours.
        </li>
      </ul>

      <h2>3. Sous-traitants ultérieurs</h2>
      <p>Le client autorise le recours aux prestataires suivants, tenus par contrat aux mêmes obligations :</p>
      <ul>
        {SOUS_TRAITANTS.map((s) => (
          <li key={s.nom}>
            <strong>{s.nom}</strong> ({s.lieu}) : {s.role}.
          </li>
        ))}
      </ul>
      <p>
        Le client est prévenu au moins 30 jours avant tout ajout ou remplacement. Il peut s&apos;y opposer pour un motif
        légitime ; à défaut d&apos;accord, il peut résilier sans frais.
      </p>

      <h2>4. Localisation</h2>
      <p>
        Les données sont hébergées en France. Aucun transfert hors de l&apos;Union européenne n&apos;a lieu, sauf ceux indiqués
        dans la liste ci-dessus et encadrés par les garanties prévues par le RGPD.
      </p>

      <h2>5. Fin du contrat</h2>
      <p>
        Le client peut exporter ses données à tout moment. À la suppression du compte, toutes les données sont effacées de la
        base et des documents immédiatement, et des sauvegardes sous 14 jours. Aucune copie n&apos;est conservée, sauf
        obligation légale.
      </p>

      <h2>6. Engagements du client</h2>
      <p>
        Le client informe ses propres clients du traitement de leurs données, dispose d&apos;une base légale pour les traiter
        (en général la préparation d&apos;un contrat à leur demande) et ne fait traiter que les données nécessaires.
      </p>

      <h2>Contact</h2>
      <p>
        <Info v={EDITEUR.email} />
      </p>
    </PageLegale>
  );
}
