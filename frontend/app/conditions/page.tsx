import type { Metadata } from "next";

import { Info, PageLegale } from "@/components/PageLegale";
import { EDITEUR } from "@/lib/legal";

export const metadata: Metadata = { title: "Conditions générales · Dicto" };

export default function Conditions() {
  return (
    <PageLegale titre="Conditions générales d'utilisation et de vente">
      <p>
        Ces conditions s&apos;appliquent entre {EDITEUR.nom} (« l&apos;éditeur »), qui édite le service Dicto, et toute
        entreprise ou tout professionnel qui crée un compte (« le client »). Dicto est réservé aux professionnels : il
        n&apos;est pas destiné aux consommateurs. Créer un compte vaut acceptation de ces conditions.
      </p>

      <h2>1. Le service</h2>
      <p>Dicto permet au client de :</p>
      <ul>
        <li>déposer ses documents (tarifs, catalogues, anciens devis) ;</li>
        <li>dicter une prestation (chantier, mission…) et obtenir un brouillon de devis établi à partir de ses propres prix ;</li>
        <li>modifier, enregistrer, imprimer et envoyer ses devis ;</li>
        <li>poser des questions à un assistant qui répond à partir de ses documents.</li>
      </ul>

      <h2>2. L&apos;intelligence artificielle est une aide</h2>
      <p>
        Les brouillons de devis et les réponses de l&apos;assistant sont produits automatiquement. Dicto signale les prix
        qu&apos;il n&apos;a pas pu vérifier dans les documents, mais le client reste seul responsable du contenu des devis
        qu&apos;il valide, envoie ou signe : prix, quantités, TVA, mentions obligatoires et conformité à sa réglementation.
        Il relit chaque devis avant de l&apos;envoyer.
      </p>

      <h2>3. Compte et sécurité</h2>
      <ul>
        <li>Le client fournit des informations exactes et garde ses identifiants confidentiels.</li>
        <li>Il est responsable de l&apos;utilisation de son compte et des comptes de ses employés.</li>
        <li>
          Il prévient l&apos;éditeur sans délai en cas d&apos;utilisation non autorisée. La double authentification est
          recommandée.
        </li>
      </ul>

      <h2>4. Les données du client</h2>
      <ul>
        <li>Les documents, prix, devis et informations sur ses propres clients restent la propriété du client.</li>
        <li>
          Ils ne servent jamais à entraîner un modèle d&apos;intelligence artificielle et ne sont jamais vendus ni partagés
          avec un autre client.
        </li>
        <li>
          Pour les données personnelles de ses propres clients, l&apos;éditeur agit comme sous-traitant du client : voir le{" "}
          <a href="/sous-traitance">contrat de sous-traitance des données</a>, qui fait partie de ces conditions.
        </li>
        <li>Le client peut exporter ses données ou supprimer son compte à tout moment, depuis la page Sécurité.</li>
      </ul>

      <h2>5. Utilisation interdite</h2>
      <p>
        Le client n&apos;utilise pas Dicto pour un usage illicite, ne tente pas d&apos;accéder aux données d&apos;un autre
        client, de perturber le service ou de le copier. En cas de manquement grave, l&apos;éditeur peut suspendre le compte
        après en avoir averti le client, sauf urgence.
      </p>

      <h2>6. Prix et paiement</h2>
      <ul>
        <li>Les prix des abonnements sont affichés avant la souscription, hors taxes. {EDITEUR.tva}.</li>
        <li>L&apos;abonnement est payable d&apos;avance, chaque mois ou chaque année selon la formule choisie.</li>
        <li>
          En cas de retard de paiement : pénalités au taux appliqué par la Banque centrale européenne à son opération de
          refinancement la plus récente, majoré de 10 points, et indemnité forfaitaire pour frais de recouvrement de 40 €
          (articles L. 441-10 et D. 441-5 du Code de commerce). Après une relance restée sans effet, l&apos;accès peut être
          suspendu ; les données restent exportables.
        </li>
        <li>Tant qu&apos;aucun abonnement payant n&apos;est proposé, le service est fourni gratuitement, en phase de test.</li>
      </ul>

      <h2>7. Durée et résiliation</h2>
      <p>
        L&apos;abonnement se renouvelle automatiquement à chaque échéance. Le client peut le résilier à tout moment : la
        résiliation prend effet à la fin de la période déjà payée. Après la fin de l&apos;abonnement, le compte reste ouvert
        pour exporter les données (devis, factures, documents) ; l&apos;éditeur peut le supprimer 12 mois plus tard, après
        en avoir prévenu le client par e-mail un mois avant. Le client peut aussi supprimer son compte lui-même : ses données
        sont alors effacées comme indiqué dans la <a href="/confidentialite">politique de confidentialité</a>. Les factures
        émises restent à sa charge de conservation (10 ans) : il les exporte avant la suppression.
      </p>

      <h2>8. Disponibilité</h2>
      <p>
        L&apos;éditeur fait de son mieux pour que Dicto soit disponible et sauvegarde les données chaque nuit (obligation de
        moyens). Des interruptions peuvent avoir lieu pour maintenance ou en cas de panne d&apos;un prestataire.
      </p>

      <h2>9. Responsabilité</h2>
      <p>
        L&apos;éditeur répond des dommages directs causés par une faute de sa part. Il ne répond pas des dommages indirects
        (perte de chiffre d&apos;affaires, de marché ou de clientèle), ni des conséquences d&apos;un devis envoyé sans
        vérification. Sa responsabilité totale est limitée aux sommes payées par le client au cours des douze derniers mois.
        Ces limites ne s&apos;appliquent pas en cas de faute lourde ou intentionnelle.
      </p>

      <h2>10. Propriété intellectuelle</h2>
      <p>
        L&apos;éditeur reste propriétaire du logiciel Dicto. Le client reçoit un droit d&apos;utilisation personnel et non
        transférable, pour ses besoins professionnels, pendant la durée de son abonnement. Il reste propriétaire de ses
        documents et de ses devis, et autorise l&apos;éditeur à les traiter uniquement pour lui fournir le service.
      </p>

      <h2>11. Force majeure</h2>
      <p>
        Aucune des parties n&apos;est responsable d&apos;un manquement causé par un événement de force majeure au sens de
        l&apos;article 1218 du Code civil (par exemple une panne générale d&apos;un hébergeur ou d&apos;un réseau). Si
        l&apos;empêchement dure plus de 30 jours, chacune peut résilier sans frais.
      </p>

      <h2>12. Modification des conditions</h2>
      <p>
        L&apos;éditeur peut faire évoluer ces conditions. Le client est prévenu au moins 30 jours avant toute modification
        importante ; s&apos;il la refuse, il peut résilier sans frais avant son entrée en vigueur.
      </p>

      <h2>13. Droit applicable et litiges</h2>
      <p>
        Ces conditions sont soumises au droit français. En cas de désaccord, les parties cherchent d&apos;abord une solution
        amiable pendant 30 jours. À défaut, le litige est porté devant le tribunal compétent selon les règles du Code de
        procédure civile.
      </p>

      <h2>Contact</h2>
      <p>
        <Info v={EDITEUR.email} />
      </p>
    </PageLegale>
  );
}
