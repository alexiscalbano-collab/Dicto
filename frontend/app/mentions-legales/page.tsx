import type { Metadata } from "next";

import { Info, PageLegale } from "@/components/PageLegale";
import { EDITEUR, HEBERGEUR } from "@/lib/legal";

export const metadata: Metadata = { title: "Mentions légales · Dicto" };

export default function MentionsLegales() {
  return (
    <PageLegale titre="Mentions légales">
      <h2>Éditeur</h2>
      <ul>
        <li>
          {EDITEUR.nom}, {EDITEUR.statut}
        </li>
        <li>
          SIRET : <Info v={EDITEUR.siret} />
        </li>
        <li>
          Adresse : <Info v={EDITEUR.adresse} />
        </li>
        <li>
          E-mail : <Info v={EDITEUR.email} />
        </li>
        <li>
          Téléphone : <Info v={EDITEUR.telephone} />
        </li>
        <li>{EDITEUR.tva}</li>
        <li>Directeur de la publication : {EDITEUR.personne}</li>
      </ul>

      <h2>Hébergeur</h2>
      <ul>
        <li>{HEBERGEUR.nom}</li>
        <li>{HEBERGEUR.adresse}</li>
        <li>Téléphone : {HEBERGEUR.telephone}</li>
      </ul>

      <h2>Propriété intellectuelle</h2>
      <p>
        Le logiciel Dicto, son code, son nom et ses contenus appartiennent à {EDITEUR.nom}. Les documents, prix et devis ajoutés
        par les utilisateurs restent leur propriété.
      </p>

      <h2>Données personnelles</h2>
      <p>
        Voir la <a href="/confidentialite">politique de confidentialité</a>. Dicto n&apos;utilise que des cookies indispensables
        à la connexion : aucun cookie publicitaire ni de mesure d&apos;audience.
      </p>
    </PageLegale>
  );
}
