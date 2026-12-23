"""Devis et factures bilingues : le français, et la langue du client en dessous.

La loi du 4 août 1994 (loi Toubon) impose le français sur les devis et les factures, surtout envers un
particulier ; une traduction peut l'accompagner. Les documents restent donc rédigés en français, aux normes
françaises, et la traduction est ajoutée sous chaque texte, en plus petit.

- Intitulés et mentions fixes : traduits ici, une fois pour toutes (TEXTES).
- Textes libres (objet, lignes, délai, conditions de paiement…) : traduits par le modèle de langage quand la
  langue est choisie, puis enregistrés avec le devis ({texte français: traduction}) et figés sur la facture.
  Si la traduction échoue, le texte reste en français seul (le document reste valable).
"""
import json
import logging
from xml.sax.saxutils import escape

from app.services import llm

log = logging.getLogger(__name__)

LANGUES = {
    "fr": "Français",
    "en": "English",
    "es": "Español",
    "de": "Deutsch",
    "it": "Italiano",
    "pt": "Português",
}
GRIS = "#64748b"

# Formulaires de rétractation : modèle de l'annexe I (B) de la directive 2011/83/UE, dans sa version de chaque langue
_RETRACTATION = {
    "en": ("<b>Model withdrawal form</b> (complete and return this form only if you wish to withdraw from the contract)<br/>"
           "To {entreprise}:<br/>"
           "I/We (*) hereby give notice that I/We (*) withdraw from my/our (*) contract of sale of the following goods (*) / "
           "for the provision of the following service (*):<br/>"
           "Ordered on (*) / received on (*): ............................<br/>"
           "Name of consumer(s): ............................<br/>"
           "Address of consumer(s): ............................<br/>"
           "Signature of consumer(s) (only if this form is notified on paper):<br/><br/>"
           "Date: ................<br/>"
           "(*) Delete as appropriate."),
    "es": ("<b>Modelo de formulario de desistimiento</b> (solo debe cumplimentar y enviar el presente formulario si desea "
           "desistir del contrato)<br/>"
           "A la atención de {entreprise}:<br/>"
           "Por la presente le comunico/comunicamos (*) que desisto de mi/desistimos de nuestro (*) contrato de venta del "
           "siguiente bien (*) / prestación del siguiente servicio (*):<br/>"
           "Pedido el (*) / recibido el (*): ............................<br/>"
           "Nombre del consumidor o de los consumidores: ............................<br/>"
           "Domicilio del consumidor o de los consumidores: ............................<br/>"
           "Firma del consumidor o de los consumidores (solo si el presente formulario se presenta en papel):<br/><br/>"
           "Fecha: ................<br/>"
           "(*) Táchese lo que no proceda."),
    "de": ("<b>Muster-Widerrufsformular</b> (Wenn Sie den Vertrag widerrufen wollen, dann füllen Sie bitte dieses Formular "
           "aus und senden Sie es zurück.)<br/>"
           "An {entreprise}:<br/>"
           "Hiermit widerrufe(n) ich/wir (*) den von mir/uns (*) abgeschlossenen Vertrag über den Kauf der folgenden "
           "Waren (*) / die Erbringung der folgenden Dienstleistung (*):<br/>"
           "Bestellt am (*) / erhalten am (*): ............................<br/>"
           "Name des/der Verbraucher(s): ............................<br/>"
           "Anschrift des/der Verbraucher(s): ............................<br/>"
           "Unterschrift des/der Verbraucher(s) (nur bei Mitteilung auf Papier):<br/><br/>"
           "Datum: ................<br/>"
           "(*) Unzutreffendes streichen."),
    "it": ("<b>Modulo di recesso tipo</b> (compilare e restituire il presente modulo solo se si desidera recedere dal "
           "contratto)<br/>"
           "Destinatario: {entreprise}<br/>"
           "Con la presente io/noi (*) notifichiamo il recesso dal mio/nostro (*) contratto di vendita dei seguenti "
           "beni (*) / di prestazione del seguente servizio (*):<br/>"
           "Ordinato il (*) / ricevuto il (*): ............................<br/>"
           "Nome del/dei consumatore(i): ............................<br/>"
           "Indirizzo del/dei consumatore(i): ............................<br/>"
           "Firma del/dei consumatore(i) (solo se il presente modulo è notificato in versione cartacea):<br/><br/>"
           "Data: ................<br/>"
           "(*) Cancellare la dicitura inutile."),
    "pt": ("<b>Modelo de formulário de livre resolução</b> (só deve preencher e devolver o presente formulário se quiser "
           "resolver o contrato)<br/>"
           "Para {entreprise}:<br/>"
           "Pela presente comunico/comunicamos (*) que resolvo/resolvemos (*) do meu/nosso (*) contrato de venda do "
           "seguinte bem (*) / para a prestação do seguinte serviço (*):<br/>"
           "Solicitado em (*) / recebido em (*): ............................<br/>"
           "Nome do(s) consumidor(es): ............................<br/>"
           "Endereço do(s) consumidor(es): ............................<br/>"
           "Assinatura do(s) consumidor(es) (só no caso de o presente formulário ser notificado em papel):<br/><br/>"
           "Data: ................<br/>"
           "(*) Riscar o que não interessa."),
}

# Clé → traduction par langue. Les {paramètres} sont remplis par le code (déjà échappés pour le PDF).
TEXTES: dict[str, dict[str, str]] = {
    "devis": {"en": "QUOTE", "es": "PRESUPUESTO", "de": "ANGEBOT", "it": "PREVENTIVO", "pt": "ORÇAMENTO"},
    "devis_court": {"en": "Quote", "es": "Presupuesto", "de": "Angebot", "it": "Preventivo", "pt": "Orçamento"},
    "facture": {"en": "INVOICE", "es": "FACTURA", "de": "RECHNUNG", "it": "FATTURA", "pt": "FATURA"},
    "acompte": {"en": "DOWN PAYMENT INVOICE", "es": "FACTURA DE ANTICIPO", "de": "ANZAHLUNGSRECHNUNG",
                "it": "FATTURA DI ACCONTO", "pt": "FATURA DE ADIANTAMENTO"},
    "avoir": {"en": "CREDIT NOTE", "es": "FACTURA RECTIFICATIVA", "de": "GUTSCHRIFT", "it": "NOTA DI CREDITO",
              "pt": "NOTA DE CRÉDITO"},
    "facture_court": {"en": "Invoice", "es": "Factura", "de": "Rechnung", "it": "Fattura", "pt": "Fatura"},
    "acompte_court": {"en": "Down payment invoice", "es": "Factura de anticipo", "de": "Anzahlungsrechnung",
                      "it": "Fattura di acconto", "pt": "Fatura de adiantamento"},
    "avoir_court": {"en": "Credit note", "es": "Factura rectificativa", "de": "Gutschrift", "it": "Nota di credito",
                    "pt": "Nota de crédito"},
    "date": {"en": "Date: {d}", "es": "Fecha: {d}", "de": "Datum: {d}", "it": "Data: {d}", "pt": "Data: {d}"},
    "valable": {"en": "Valid until {d} ({n} days)", "es": "Válido hasta el {d} ({n} días)", "de": "Gültig bis {d} ({n} Tage)",
                "it": "Valido fino al {d} ({n} giorni)", "pt": "Válido até {d} ({n} dias)"},
    "gratuit": {"en": "Free quote", "es": "Presupuesto gratuito", "de": "Kostenloses Angebot", "it": "Preventivo gratuito",
                "pt": "Orçamento gratuito"},
    "payant": {"en": "Chargeable quote", "es": "Presupuesto de pago", "de": "Kostenpflichtiges Angebot",
               "it": "Preventivo a pagamento", "pt": "Orçamento pago"},
    "client": {"en": "Client", "es": "Cliente", "de": "Kunde", "it": "Cliente", "pt": "Cliente"},
    "Adresse du chantier": {"en": "Site address", "es": "Dirección de la obra", "de": "Adresse der Baustelle",
                            "it": "Indirizzo del cantiere", "pt": "Morada da obra"},
    "Adresse du client": {"en": "Client address", "es": "Dirección del cliente", "de": "Adresse des Kunden",
                          "it": "Indirizzo del cliente", "pt": "Morada do cliente"},
    "Adresse du client et du chantier": {"en": "Client and site address", "es": "Dirección del cliente y de la obra",
                                         "de": "Adresse des Kunden und der Baustelle",
                                         "it": "Indirizzo del cliente e del cantiere", "pt": "Morada do cliente e da obra"},
    "objet": {"en": "Subject", "es": "Objeto", "de": "Gegenstand", "it": "Oggetto", "pt": "Objeto"},
    "debut_travaux": {"en": "Start date and duration of the work", "es": "Fecha de inicio y duración de las obras",
                      "de": "Beginn und Dauer der Arbeiten", "it": "Data di inizio e durata dei lavori",
                      "pt": "Data de início e duração dos trabalhos"},
    "debut_prestation": {"en": "Start date and duration of the service", "es": "Fecha de inicio y duración del servicio",
                         "de": "Beginn und Dauer der Leistung", "it": "Data di inizio e durata della prestazione",
                         "pt": "Data de início e duração do serviço"},
    "designation": {"en": "Description", "es": "Descripción", "de": "Bezeichnung", "it": "Descrizione", "pt": "Descrição"},
    "qte": {"en": "Qty", "es": "Cant.", "de": "Menge", "it": "Q.tà", "pt": "Qtd."},
    "unite": {"en": "Unit", "es": "Unidad", "de": "Einheit", "it": "Unità", "pt": "Unid."},
    "pu": {"en": "Unit price excl. VAT", "es": "Precio unit. sin IVA", "de": "Einzelpreis netto",
           "it": "Prezzo unit. IVA escl.", "pt": "Preço unit. s/ IVA"},
    "tva": {"en": "VAT", "es": "IVA", "de": "MwSt.", "it": "IVA", "pt": "IVA"},
    "total_ht": {"en": "Total excl. VAT", "es": "Total sin IVA", "de": "Gesamt netto", "it": "Totale IVA escl.",
                 "pt": "Total s/ IVA"},
    "non_applicable": {"en": "not applicable", "es": "no aplicable", "de": "entfällt", "it": "non applicabile",
                       "pt": "não aplicável"},
    "tva_taux": {"en": "VAT {t} %", "es": "IVA {t} %", "de": "MwSt. {t} %", "it": "IVA {t} %", "pt": "IVA {t} %"},
    "tva_sur": {"en": "VAT {t} % on {b}", "es": "IVA {t} % sobre {b}", "de": "MwSt. {t} % auf {b}", "it": "IVA {t} % su {b}",
                "pt": "IVA {t} % sobre {b}"},
    "ttc": {"en": "Total incl. VAT", "es": "Total con IVA", "de": "Gesamtbetrag brutto", "it": "Totale IVA incl.",
            "pt": "Total c/ IVA"},
    "ttc_a_payer": {"en": "Total due incl. VAT", "es": "Total a pagar con IVA", "de": "Zu zahlender Bruttobetrag",
                    "it": "Totale da pagare IVA incl.", "pt": "Total a pagar c/ IVA"},
    "ttc_avoir": {"en": "Credit note total incl. VAT", "es": "Total rectificado con IVA", "de": "Gutschriftsbetrag brutto",
                  "it": "Totale nota di credito IVA incl.", "pt": "Total da nota de crédito c/ IVA"},
    "ttc_acompte": {"en": "Down payment due incl. VAT", "es": "Anticipo a pagar con IVA", "de": "Zu zahlende Anzahlung brutto",
                    "it": "Acconto da pagare IVA incl.", "pt": "Adiantamento a pagar c/ IVA"},
    "franchise": {"en": "VAT not applicable (French small business VAT exemption)",
                  "es": "IVA no aplicable (franquicia del IVA, derecho francés)",
                  "de": "Keine Umsatzsteuer (Kleinunternehmerregelung nach französischem Recht)",
                  "it": "IVA non applicabile (regime di franchigia, diritto francese)",
                  "pt": "IVA não aplicável (regime de franquia, direito francês)"},
    "conditions": {"en": "Terms", "es": "Condiciones", "de": "Bedingungen", "it": "Condizioni", "pt": "Condições"},
    "paiement": {"en": "Payment", "es": "Pago", "de": "Zahlung", "it": "Pagamento", "pt": "Pagamento"},
    "validite": {"en": "Validity: this quote is valid for {n} days from its date.",
                 "es": "Validez: este presupuesto es válido durante {n} días a partir de su fecha.",
                 "de": "Gültigkeit: dieses Angebot ist {n} Tage ab seinem Datum gültig.",
                 "it": "Validità: il presente preventivo è valido {n} giorni dalla sua data.",
                 "pt": "Validade: este orçamento é válido por {n} dias a contar da sua data."},
    "delai_travaux": {"en": "Timeframe: unless another date is agreed, the work will be carried out no later than 30 days after the quote is signed.",
                      "es": "Plazo: salvo fecha acordada, las obras se realizarán a más tardar 30 días después de la firma del presupuesto.",
                      "de": "Frist: sofern kein Termin vereinbart ist, werden die Arbeiten spätestens 30 Tage nach Unterzeichnung des Angebots ausgeführt.",
                      "it": "Termine: in mancanza di una data concordata, i lavori saranno eseguiti entro 30 giorni dalla firma del preventivo.",
                      "pt": "Prazo: na falta de data acordada, os trabalhos serão realizados no máximo 30 dias após a assinatura do orçamento."},
    "delai_prestation": {"en": "Timeframe: unless another date is agreed, the service will be performed no later than 30 days after the quote is signed.",
                         "es": "Plazo: salvo fecha acordada, el servicio se prestará a más tardar 30 días después de la firma del presupuesto.",
                         "de": "Frist: sofern kein Termin vereinbart ist, wird die Leistung spätestens 30 Tage nach Unterzeichnung des Angebots erbracht.",
                         "it": "Termine: in mancanza di una data concordata, la prestazione sarà eseguita entro 30 giorni dalla firma del preventivo.",
                         "pt": "Prazo: na falta de data acordada, o serviço será prestado no máximo 30 dias após a assinatura do orçamento."},
    "dechets": {"en": "Waste management", "es": "Gestión de residuos", "de": "Abfallentsorgung", "it": "Gestione dei rifiuti",
                "pt": "Gestão de resíduos"},
    "mentions": {"en": "Legal notices", "es": "Menciones legales", "de": "Rechtliche Hinweise", "it": "Note legali",
                 "pt": "Menções legais"},
    "assurance_decennale": {"en": "Ten-year builder's liability insurance (« décennale »)",
                            "es": "Seguro de responsabilidad civil decenal", "de": "Zehnjährige Baugewährleistungsversicherung (« décennale »)",
                            "it": "Assicurazione di responsabilità civile decennale", "pt": "Seguro de responsabilidade civil decenal"},
    "assurance_rc": {"en": "Professional liability insurance", "es": "Seguro de responsabilidad civil profesional",
                     "de": "Berufshaftpflichtversicherung", "it": "Assicurazione di responsabilità civile professionale",
                     "pt": "Seguro de responsabilidade civil profissional"},
    "assurance_aupres": {"en": "{a} taken out with {nom}", "es": "{a} contratado con {nom}", "de": "{a} abgeschlossen bei {nom}",
                         "it": "{a} stipulata con {nom}", "pt": "{a} subscrito junto de {nom}"},
    "assurance_contrat": {"en": ", policy no. {c}", "es": ", póliza n.º {c}", "de": ", Vertragsnr. {c}", "it": ", polizza n. {c}",
                          "pt": ", apólice n.º {c}"},
    "assurance_zone": {"en": ", covering work carried out in {z}", "es": ", que cubre las obras realizadas en {z}",
                       "de": ", für in {z} ausgeführte Arbeiten", "it": ", a copertura dei lavori eseguiti in {z}",
                       "pt": ", que cobre os trabalhos realizados em {z}"},
    "mediateur": {"en": "In the event of a dispute, the consumer client may refer the matter free of charge to the consumer mediator: {m}",
                  "es": "En caso de litigio, el cliente consumidor puede acudir gratuitamente al mediador de consumo: {m}",
                  "de": "Bei Streitigkeiten kann sich der Verbraucher kostenlos an die Verbraucherschlichtungsstelle wenden: {m}",
                  "it": "In caso di controversia, il cliente consumatore può rivolgersi gratuitamente al mediatore dei consumatori: {m}",
                  "pt": "Em caso de litígio, o cliente consumidor pode recorrer gratuitamente ao mediador de consumo: {m}"},
    "retractation": {"en": "Consumer client, quote signed away from the business premises (at home, for example): the client has 14 days from signing to withdraw (French Consumer Code, art. L. 221-18 et seq.), using the form below, and no payment may be requested before 7 days (art. L. 221-10).",
                     "es": "Cliente consumidor, presupuesto firmado fuera del establecimiento de la empresa (en su domicilio, por ejemplo): dispone de 14 días desde la firma para desistir (Código de consumo francés, art. L. 221-18 y siguientes), con el formulario siguiente, y no se le puede exigir ningún pago antes de 7 días (art. L. 221-10).",
                     "de": "Verbraucher, Angebot außerhalb der Geschäftsräume unterzeichnet (z. B. bei ihm zu Hause): er hat ab der Unterzeichnung 14 Tage Widerrufsrecht (franz. Verbrauchergesetzbuch, Art. L. 221-18 ff.), mit dem untenstehenden Formular, und vor Ablauf von 7 Tagen darf keine Zahlung verlangt werden (Art. L. 221-10).",
                     "it": "Cliente consumatore, preventivo firmato fuori dai locali dell'impresa (ad esempio a domicilio): dispone di 14 giorni dalla firma per recedere (Codice del consumo francese, art. L. 221-18 e seguenti), con il modulo sottostante, e nessun pagamento può essere richiesto prima di 7 giorni (art. L. 221-10).",
                     "pt": "Cliente consumidor, orçamento assinado fora do estabelecimento da empresa (no domicílio, por exemplo): dispõe de 14 dias a contar da assinatura para resolver o contrato (Código do Consumo francês, art. L. 221-18 e seguintes), com o formulário abaixo, e nenhum pagamento pode ser exigido antes de 7 dias (art. L. 221-10)."},
    "bon_accord": {"en": "Client's approval", "es": "Conformidad del cliente", "de": "Einverständnis des Kunden",
                   "it": "Accettazione del cliente", "pt": "Aceitação do cliente"},
    "accepte_en_ligne": {"en": "Accepted online on {d} at {h} by {nom}, with the statement « {m} » (simple electronic signature; IP address {ip}).",
                         "es": "Aceptado en línea el {d} a las {h} por {nom}, con la mención « {m} » (firma electrónica simple; dirección IP {ip}).",
                         "de": "Online angenommen am {d} um {h} von {nom}, mit dem Vermerk « {m} » (einfache elektronische Signatur; IP-Adresse {ip}).",
                         "it": "Accettato online il {d} alle {h} da {nom}, con la dicitura « {m} » (firma elettronica semplice; indirizzo IP {ip}).",
                         "pt": "Aceite online em {d} às {h} por {nom}, com a menção « {m} » (assinatura eletrónica simples; endereço IP {ip})."},
    "mention_manuscrite": {"en": "Handwritten statement « {m} » (in French), date and signature:",
                           "es": "Mención manuscrita « {m} » (en francés), fecha y firma:",
                           "de": "Handschriftlicher Vermerk « {m} » (auf Französisch), Datum und Unterschrift:",
                           "it": "Dicitura scritta a mano « {m} » (in francese), data e firma:",
                           "pt": "Menção manuscrita « {m} » (em francês), data e assinatura:"},
    "pour": {"en": "For {nom}", "es": "Por {nom}", "de": "Für {nom}", "it": "Per {nom}", "pt": "Por {nom}"},
    "date_signature": {"en": "Date and signature:", "es": "Fecha y firma:", "de": "Datum und Unterschrift:",
                       "it": "Data e firma:", "pt": "Data e assinatura:"},
    "a_decouper": {"en": "cut here", "es": "recortar aquí", "de": "hier abtrennen", "it": "ritagliare qui", "pt": "recortar aqui"},
    "travaux_le": {"en": "Work completed on {d}", "es": "Obras realizadas el {d}", "de": "Arbeiten ausgeführt am {d}",
                   "it": "Lavori eseguiti il {d}", "pt": "Trabalhos realizados em {d}"},
    "prestation_le": {"en": "Service performed on {d}", "es": "Servicio prestado el {d}", "de": "Leistung erbracht am {d}",
                      "it": "Prestazione eseguita il {d}", "pt": "Serviço prestado em {d}"},
    "annule": {"en": "Cancels invoice no. {n} dated {d}", "es": "Anula la factura n.º {n} del {d}",
               "de": "Storniert Rechnung Nr. {n} vom {d}", "it": "Annulla la fattura n. {n} del {d}",
               "pt": "Anula a fatura n.º {n} de {d}"},
    "selon_devis": {"en": "As per quote no. {n}", "es": "Según presupuesto n.º {n}", "de": "Gemäß Angebot Nr. {n}",
                    "it": "Secondo il preventivo n. {n}", "pt": "Conforme orçamento n.º {n}"},
    "nature": {"en": "Type of transaction: provision of services", "es": "Naturaleza de la operación: prestación de servicios",
               "de": "Art des Umsatzes: Dienstleistung", "it": "Natura dell'operazione: prestazione di servizi",
               "pt": "Natureza da operação: prestação de serviços"},
    "motif": {"en": "Reason for the credit note", "es": "Motivo de la rectificación", "de": "Grund der Gutschrift",
              "it": "Motivo della nota di credito", "pt": "Motivo da nota de crédito"},
    "acompte_du": {"en": "Down payment no. {n} dated {d}", "es": "Anticipo n.º {n} del {d}", "de": "Anzahlung Nr. {n} vom {d}",
                   "it": "Acconto n. {n} del {d}", "pt": "Adiantamento n.º {n} de {d}"},
    "reste": {"en": "Balance due", "es": "Saldo pendiente", "de": "Restbetrag", "it": "Saldo da pagare", "pt": "Saldo a pagar"},
    "payee": {"en": "Paid on {d}", "es": "Pagada el {d}", "de": "Bezahlt am {d}", "it": "Pagata il {d}", "pt": "Paga em {d}"},
    "echeance": {"en": "Due date", "es": "Fecha de vencimiento", "de": "Fälligkeitsdatum", "it": "Data di scadenza",
                 "pt": "Data de vencimento"},
    "escompte": {"en": "No discount for early payment.", "es": "Sin descuento por pronto pago.",
                 "de": "Kein Skonto bei vorzeitiger Zahlung.", "it": "Nessuno sconto per pagamento anticipato.",
                 "pt": "Sem desconto por pagamento antecipado."},
    "penalites": {"en": "Late payment penalties: the interest rate applied by the European Central Bank to its most recent refinancing operation, plus 10 percentage points.",
                  "es": "En caso de retraso en el pago, se devengarán penalizaciones al tipo de interés aplicado por el Banco Central Europeo a su operación de refinanciación más reciente, incrementado en 10 puntos.",
                  "de": "Bei Zahlungsverzug fallen Verzugszinsen in Höhe des Zinssatzes der jüngsten Refinanzierungsoperation der Europäischen Zentralbank zuzüglich 10 Prozentpunkten an.",
                  "it": "In caso di ritardo nel pagamento sono dovute penali al tasso applicato dalla Banca centrale europea alla sua più recente operazione di rifinanziamento, maggiorato di 10 punti.",
                  "pt": "Em caso de atraso no pagamento, são devidas penalidades à taxa de juro aplicada pelo Banco Central Europeu na sua operação de refinanciamento mais recente, acrescida de 10 pontos."},
    "indemnite": {"en": "Business clients: fixed compensation of €40 for recovery costs in the event of late payment (French Commercial Code, art. L. 441-10 and D. 441-5).",
                  "es": "Cliente profesional: indemnización fija de 40 € por gastos de cobro en caso de retraso (Código de comercio francés, art. L. 441-10 y D. 441-5).",
                  "de": "Geschäftskunden: Pauschale von 40 € für Beitreibungskosten bei Zahlungsverzug (franz. Handelsgesetzbuch, Art. L. 441-10 und D. 441-5).",
                  "it": "Cliente professionale: indennità forfettaria di 40 € per spese di recupero in caso di ritardo (Codice di commercio francese, art. L. 441-10 e D. 441-5).",
                  "pt": "Cliente profissional: indemnização fixa de 40 € por custos de cobrança em caso de atraso (Código Comercial francês, art. L. 441-10 e D. 441-5)."},
    "acompte_ligne": {"en": "Down payment of {p} % on quote no. {n}", "es": "Anticipo del {p} % sobre el presupuesto n.º {n}",
                      "de": "Anzahlung von {p} % auf Angebot Nr. {n}", "it": "Acconto del {p} % sul preventivo n. {n}",
                      "pt": "Adiantamento de {p} % sobre o orçamento n.º {n}"},
    "acompte_part": {"en": " (portion at {t} % VAT)", "es": " (parte al {t} % de IVA)", "de": " (Anteil zu {t} % MwSt.)",
                     "it": " (quota al {t} % di IVA)", "pt": " (parte a {t} % de IVA)"},
    "traduction": {"en": "French is the reference language; the translation is provided for information.",
                   "es": "El francés es el idioma de referencia; la traducción se facilita a título informativo.",
                   "de": "Maßgeblich ist die französische Fassung; die Übersetzung dient der Information.",
                   "it": "Fa fede il testo francese; la traduzione è fornita a titolo informativo.",
                   "pt": "O francês é a língua de referência; a tradução é fornecida a título informativo."},
}

UNITES = {
    "forfait": {"en": "lump sum", "es": "global", "de": "pauschal", "it": "forfait", "pt": "global"},
    "jour": {"en": "day", "es": "día", "de": "Tag", "it": "giorno", "pt": "dia"},
    "jours": {"en": "days", "es": "días", "de": "Tage", "it": "giorni", "pt": "dias"},
    "heure": {"en": "hour", "es": "hora", "de": "Stunde", "it": "ora", "pt": "hora"},
    "heures": {"en": "hours", "es": "horas", "de": "Stunden", "it": "ore", "pt": "horas"},
    "u": {"en": "unit", "es": "ud.", "de": "Stk.", "it": "pz.", "pt": "un."},
    "ml": {"en": "lin. m", "es": "m lineal", "de": "lfd. m", "it": "m lineare", "pt": "m linear"},
    "ens": {"en": "set", "es": "conjunto", "de": "Satz", "it": "insieme", "pt": "conjunto"},
    "lot": {"en": "lot", "es": "lote", "de": "Los", "it": "lotto", "pt": "lote"},
    "mois": {"en": "month", "es": "mes", "de": "Monat", "it": "mese", "pt": "mês"},
}


def valide(langue: str | None) -> str:
    return langue if langue in LANGUES else "fr"


class Bilingue:
    """Textes d'un document : le français tel quel, suivi de la traduction (en gris, en italique) si la langue
    n'est pas le français. Tout ce qui est renvoyé est du balisage ReportLab déjà échappé."""

    def __init__(self, langue: str | None, traductions: dict | None = None):
        self.langue = valide(langue)
        self.traductions = traductions or {}

    @property
    def actif(self) -> bool:
        return self.langue != "fr"

    def _sous(self, texte: str, taille: str = "") -> str:
        attr = f' size="{taille}"' if taille else ""
        return f'<br/><font color="{GRIS}"{attr}><i>{texte}</i></font>'

    def cle(self, cle: str, **valeurs) -> str:
        """Traduction d'un intitulé fixe (vide en français ou si la clé n'a pas de traduction)."""
        if not self.actif or cle not in TEXTES:
            return ""
        return TEXTES[cle][self.langue].format(**valeurs)

    def b(self, francais: str, cle: str, taille: str = "", **valeurs) -> str:
        """« Français » + traduction de l'intitulé en dessous."""
        traduit = self.cle(cle, **valeurs)
        return francais + (self._sous(traduit, taille) if traduit else "")

    def slash(self, francais: str, cle: str) -> str:
        """« Objet / Subject » : pour les petites étiquettes en début de ligne."""
        traduit = self.cle(cle)
        return f"{francais} / {traduit}" if traduit else francais

    def libre(self, source: str | None, francais_html: str, taille: str = "") -> str:
        """Texte saisi : français (déjà mis en forme) + traduction enregistrée, s'il y en a une."""
        if not self.actif or not source:
            return francais_html
        traduit = self.traductions.get(source.strip())
        if not traduit or traduit.strip() == source.strip():
            return francais_html
        return francais_html + self._sous(escape(traduit).replace("\n", "<br/>"), taille)

    def unite(self, unite: str, francais_html: str) -> str:
        if not self.actif:
            return francais_html
        traduit = UNITES.get(unite.strip().lower(), {}).get(self.langue)
        return francais_html + (self._sous(escape(traduit)) if traduit else "")

    def formulaire(self, entreprise: str) -> str:
        return _RETRACTATION[self.langue].format(entreprise=entreprise) if self.actif else ""

# E-mails d'envoi : le message français, puis sa traduction
TEXTES.update({
    "email_devis": {
        "en": "Hello,\n\nPlease find attached our quote {n} for: {t}.\nAmount: {m} incl. VAT.\n\n{accepter}\n\nKind regards,\n{nom}",
        "es": "Buenos días:\n\nAdjuntamos nuestro presupuesto {n} para: {t}.\nImporte: {m} con IVA.\n\n{accepter}\n\nAtentamente,\n{nom}",
        "de": "Guten Tag,\n\nanbei erhalten Sie unser Angebot {n} für: {t}.\nBetrag: {m} brutto.\n\n{accepter}\n\nMit freundlichen Grüßen\n{nom}",
        "it": "Buongiorno,\n\nin allegato il nostro preventivo {n} per: {t}.\nImporto: {m} IVA inclusa.\n\n{accepter}\n\nCordiali saluti,\n{nom}",
        "pt": "Bom dia,\n\nSegue em anexo o nosso orçamento {n} para: {t}.\nMontante: {m} c/ IVA.\n\n{accepter}\n\nCom os melhores cumprimentos,\n{nom}",
    },
    "accepter_lien": {
        "en": "To accept it online in one click:\n{url}\n\nOr return it signed with the statement « {m} » (in French).",
        "es": "Para aceptarlo en línea con un clic:\n{url}\n\nO devuélvalo firmado con la mención « {m} » (en francés).",
        "de": "Mit einem Klick online annehmen:\n{url}\n\nOder senden Sie es unterschrieben mit dem Vermerk « {m} » (auf Französisch) zurück.",
        "it": "Per accettarlo online con un clic:\n{url}\n\nOppure rispeditelo firmato con la dicitura « {m} » (in francese).",
        "pt": "Para o aceitar online com um clique:\n{url}\n\nOu devolva-o assinado com a menção « {m} » (em francês).",
    },
    "accepter_sans_lien": {
        "en": "To accept it, return it signed with the statement « {m} » (in French).",
        "es": "Para aceptarlo, devuélvalo firmado con la mención « {m} » (en francés).",
        "de": "Zur Annahme senden Sie es bitte unterschrieben mit dem Vermerk « {m} » (auf Französisch) zurück.",
        "it": "Per accettarlo, rispeditelo firmato con la dicitura « {m} » (in francese).",
        "pt": "Para o aceitar, devolva-o assinado com a menção « {m} » (em francês).",
    },
    "email_facture": {
        "en": "Hello,\n\nPlease find attached our {quoi} {n} for: {t}.\n{montant}\n\nKind regards,\n{nom}",
        "es": "Buenos días:\n\nAdjuntamos nuestra {quoi} {n} para: {t}.\n{montant}\n\nAtentamente,\n{nom}",
        "de": "Guten Tag,\n\nanbei erhalten Sie unsere {quoi} {n} für: {t}.\n{montant}\n\nMit freundlichen Grüßen\n{nom}",
        "it": "Buongiorno,\n\nin allegato la nostra {quoi} {n} per: {t}.\n{montant}\n\nCordiali saluti,\n{nom}",
        "pt": "Bom dia,\n\nSegue em anexo a nossa {quoi} {n} para: {t}.\n{montant}\n\nCom os melhores cumprimentos,\n{nom}",
    },
    "montant_avoir": {"en": "Amount: {m} incl. VAT in your favour.", "es": "Importe: {m} con IVA a su favor.",
                      "de": "Betrag: {m} brutto zu Ihren Gunsten.", "it": "Importo: {m} IVA inclusa a vostro favore.",
                      "pt": "Montante: {m} c/ IVA a seu favor."},
    "montant_a_payer": {"en": "Amount due: {m} incl. VAT, by {d}.", "es": "Importe a pagar: {m} con IVA, antes del {d}.",
                        "de": "Zu zahlen: {m} brutto bis zum {d}.", "it": "Importo da pagare: {m} IVA inclusa, entro il {d}.",
                        "pt": "Montante a pagar: {m} c/ IVA, até {d}."},
})


def email_bilingue(langue: str | None, francais: str, cle: str, **valeurs) -> str:
    """Message français, puis sa traduction séparée par un trait (texte brut, pas de balisage)."""
    langue = valide(langue)
    if langue == "fr" or cle not in TEXTES:
        return francais
    return f"{francais}\n\n— {LANGUES[langue]} —\n\n{TEXTES[cle][langue].format(**valeurs)}"


def nom_commun(texte: str, langue: str | None) -> str:
    """« Invoice » → « invoice » au milieu d'une phrase (sauf en allemand, où les noms gardent leur majuscule)."""
    return texte if valide(langue) == "de" else texte[:1].lower() + texte[1:]


# ---------- Traduction des textes libres par le modèle de langage ----------

SCHEMA = {
    "type": "object",
    "properties": {"traductions": {"type": "array", "items": {"type": "string"}}},
    "required": ["traductions"],
}


def traduire(textes: list[str], langue: str) -> dict[str, str]:
    """Traduit des textes français ; {texte: traduction}. Lève llm.LLMIndisponible ou llm.ReponseInvalide."""
    textes = list(dict.fromkeys(t.strip() for t in textes if t and t.strip()))
    if not textes or valide(langue) == "fr":
        return {}
    systeme = (
        f"Tu traduis des textes de devis et de factures d'une entreprise française, du français vers : {LANGUES[langue]}. "
        "Traduction fidèle et professionnelle, sans rien ajouter ni retirer. Garde tels quels les nombres, les montants, "
        "les dimensions, les références, les marques, les noms propres et les numéros d'articles de loi. "
        "Réponds en JSON : {\"traductions\": [...]}, une traduction par texte, dans le même ordre."
    )
    donnees = llm.appeler_json(systeme, json.dumps({"textes": textes}, ensure_ascii=False), SCHEMA)
    resultat = donnees.get("traductions")
    if not isinstance(resultat, list) or len(resultat) != len(textes) or not all(isinstance(x, str) for x in resultat):
        raise llm.ReponseInvalide("Traduction incomplète.")
    return {source: cible.strip()[:1000] for source, cible in zip(textes, resultat) if cible.strip()}


def completer(existantes: dict | None, textes: list[str], langue: str) -> tuple[dict, bool]:
    """Ajoute les traductions manquantes. Renvoie (traductions utiles, tout est traduit).
    Ne garde que les textes encore présents, pour que le dictionnaire ne grossisse pas à chaque modification."""
    textes = [t.strip() for t in textes if t and t.strip()]
    if valide(langue) == "fr":
        return {}, True
    garde = {t: v for t, v in (existantes or {}).items() if t in textes}
    manquants = [t for t in textes if t not in garde]
    if manquants:
        try:
            garde.update(traduire(manquants, langue))
        except (llm.LLMIndisponible, llm.ReponseInvalide) as erreur:
            log.warning("Traduction impossible (%s) : textes laissés en français", erreur)
    return garde, all(t in garde for t in textes)
