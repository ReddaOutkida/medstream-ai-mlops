"""Jeu de données cliniques synthétiques pour la classification de triage médical.

Toutes les données sont purement synthétiques et désidentifiées (aucune donnée patient réelle).
Trois niveaux de triage clinique :
- 0 : ROUTINE (suivi stable, symptômes niés, contrôle normal)
- 1 : TREATMENT (prescription médicamenteuse, ajustement thérapeutique, examen programmé)
- 2 : URGENT (symptôme aigu, détresse respiratoire, douleur thoracique, alerte clinique)
"""

from sklearn.model_selection import train_test_split

CLASS_LABELS: dict[int, str] = {
    0: "ROUTINE",
    1: "TREATMENT",
    2: "URGENT",
}

_ROUTINE_SAMPLES: list[str] = [
    "Patient stable sans fièvre ni douleur lors du contrôle annuel.",
    "Tension artérielle normale, pas de céphalées ni de vertiges rapportés.",
    "Bilan de routine satisfaisant, aucune plainte respiratoire.",
    "Le patient nie toute douleur thoracique et dort bien la nuit.",
    "Examen physique normal, auscultation pulmonaire claire et symétrique.",
    "Contrôle post-opératoire rassurant, cicatrisation propre sans infection.",
    "Pas de toux ni de dyspnée, état général conservé.",
    "Consultation de suivi habituel, constante hémodynamique stable.",
    "Absence d'œdème des membres inférieurs, rythme cardiaque régulier.",
    "Patient asymptomatique ce jour, maintien de l'hygiène de vie.",
    "Reprise d'activité physique progressive sans essoufflement.",
    "Aucune allergie médicamenteuse connue, bilan clinique rassurant.",
    "Pas de nausées, transit normal, appétit conservé.",
    "Suivi pédiatrique normal, croissance pondérale régulière.",
    "Vaccination à jour, aucun symptôme infectieux observé.",
    "Examen abdominal souple et indolore sans défense.",
    "Vision stable au contrôle ophtalmologique annuel.",
    "Pas de fièvre depuis dix jours, guérison complète confirmée.",
    "Bilan biologique antérieur normal, aucune anomalie détectée.",
    "Le patient se sent bien et ne présente aucun signe d'alerte.",
    "Normal follow-up visit, no fever, no chest pain reported.",
    "Vital signs stable during routine annual physical examination.",
    "Patient denies headache or shortness of breath today.",
    "Clear lung sounds bilaterally, routine checkup unremarkable.",
    "No acute distress observed, healthy lifestyle reinforced.",
    "Bien-être général satisfaisant lors de la visite de contrôle.",
    "Poids stable, glycémie à jeun dans les normes attendues.",
    "Absence de douleur articulaire au niveau du genou gauche.",
    "Sommeil réparateur, pas de fatigue inhabituelle signalée.",
    "Contrôle dentaire normal sans carie ni inflammation gingivale.",
    "Pas de palpitations, fréquence cardiaque régulière au repos.",
    "Évolution favorable sans complication après le repos.",
    "Aucune fièvre, gorge propre, examen ORL strictement normal.",
    "Hydratation correcte et récupération complète confirmée.",
    "Suivi annuel sans particularité, prochain rendez-vous dans un an.",
    "Patient rassuré, absence totale de symptômes digestifs.",
    "Fonction rénale stable sur le dernier bilan de contrôle.",
    "Pression artérielle équilibrée à domicile selon le carnet.",
    "Aucune gêne fonctionnelle lors de la marche quotidienne.",
    "Bilan de santé préventif tout à fait normal pour l'âge.",
]

_TREATMENT_SAMPLES: list[str] = [
    "Prescription d'amoxicilline 500mg par voie orale trois fois par jour.",
    "Renouvellement de metformine 850mg matin et soir avec contrôle HbA1c.",
    "Prévoir une radiographie thoracique et un bilan sanguin la semaine prochaine.",
    "Introduction de lisinopril 10mg une fois par jour pour hypertension modérée.",
    "Prescription de paracétamol 1000mg si douleur ou fièvre modérée.",
    "Programmer une échographie abdominale de contrôle en ambulatoire.",
    "Ajustement du traitement par ibuprofène 400mg pendant cinq jours.",
    "Demande d'IRM du genou gauche pour bilan ligamentaire programmé.",
    "Prescription d'un bilan lipidique et d'une prise de sang à jeun.",
    "Poursuite du traitement antihypertenseur avec surveillance tensionnelle.",
    "Ajout de vitamine D et prescription d'une ostéodensitométrie.",
    "Ordonnance de kinésithérapie pour rééducation lombaire sur dix séances.",
    "Planifier un scanner sinusien pour sinusite chronique persistante.",
    "Adaptation posologique de lévothyroxine selon le dernier dosage TSH.",
    "Prescription d'un spray nasal corticoïde pendant deux semaines.",
    "Renouvellement d'ordonnance trimestrielle pour asthme léger contrôlé.",
    "Demande de consultation spécialisée en cardiologie pour bilan annuel.",
    "Prescription d'antibiotique oral pour otite aiguë non compliquée.",
    "Programmer une endoscopie digestive haute à jeun le mois prochain.",
    "Administration d'un rappel vaccinal antitétanique en consultation.",
    "Prescribe amoxicillin 500mg orally three times daily for seven days.",
    "Schedule outpatient knee MRI and routine blood work next week.",
    "Renew metformin 850mg daily and order lipid panel follow-up.",
    "Adjust lisinopril dosage and schedule blood pressure recheck.",
    "Order chest X-ray and prescribe ibuprofen 400mg as needed.",
    "Prescription d'un traitement antifongique local pendant quatorze jours.",
    "Prévoir un électrocardiogramme de contrôle avant reprise sportive.",
    "Mise en place d'un pansement stérile et soins infirmiers à domicile.",
    "Ordonnance de fer oral pendant trois mois avec contrôle ferritine.",
    "Planifier un holter tensionnel sur vingt-quatre heures.",
    "Prescription d'un collyre antibiotique pour conjonctivite simple.",
    "Demande de spirométrie programmée pour suivi respiratoire.",
    "Ajustement du traitement antalgique avec paracétamol codéiné le soir.",
    "Renouvellement de statine et conseils diététiques associés.",
    "Prévoir une analyse d'urines cytobactériologique au laboratoire.",
    "Prescription d'un inhibiteur de la pompe à protons pendant un mois.",
    "Programmation d'un bilan hépatique complet avant modification de dose.",
    "Ordonnance de bas de contention classe deux pour insuffisance veineuse.",
    "Planifier une visite de suivi thérapeutique dans trois semaines.",
    "Prescription de magnésium et bilan thyroïdien de contrôle.",
]

_URGENT_SAMPLES: list[str] = [
    "Douleur thoracique aiguë constrictive irradiant dans le bras gauche.",
    "Détresse respiratoire sévère avec dyspnée de repos et cyanose.",
    "Fièvre élevée à quarante degrés avec raideur de nuque brutale.",
    "Perte de connaissance brutale avec chute et traumatisme crânien.",
    "Déficit moteur brutal du membre supérieur droit et trouble du langage.",
    "Suspicion d'infarctus du myocarde, appel immédiat du SAMU et ECG urgent.",
    "Hémorragie digestive active avec hématémèse et hypotension marquée.",
    "Crise d'asthme aiguë grave ne répondant pas aux bronchodilatateurs.",
    "Douleur abdominale brutale en coup de poignard avec défense généralisée.",
    "Réaction anaphylactique sévère avec œdème de Quincke et malaise.",
    "Palpitations rapides à cent soixante battements avec sueurs profuses.",
    "Convulsions généralisées prolongées nécessitant prise en charge urgente.",
    "SpO2 effondrée à quatre-vingt-cinq pour cent avec polypnée intense.",
    "Céphalée brutale en coup de tonnerre avec vomissements en jet.",
    "Douleur aiguë du mollet avec dyspnée brutale suspectant embolie pulmonaire.",
    "Choc septique suspecté, marbrures cutanées et confusion aiguë.",
    "Traumatisme thoracique violent après accident avec détresse ventilatoire.",
    "Glycémie critique très basse avec coma hypoglycémique.",
    "Brûlure étendue du second degré profond nécessitant transfert immédiat.",
    "Syndrome coronarien aigu suspecté, transfert en unité de soins intensifs.",
    "Acute crushing chest pain radiating to the left arm with diaphoresis.",
    "Severe shortness of breath and sudden oxygen desaturation requiring ER.",
    "Sudden right arm weakness and slurred speech, suspect acute stroke.",
    "High fever forty degrees with neck stiffness and altered mental status.",
    "Severe anaphylaxis with laryngeal edema and rapid hypotension.",
    "Douleur lombaire insoutenable avec fièvre et frissons intenses.",
    "Hémoptysie abondante brutale nécessitant scanner thoracique en urgence.",
    "Bradycardie sévère symptomatique avec malaise lipothymique imminent.",
    "Tension artérielle critique à vingt-deux avec trouble visuel brutal.",
    "État de mal épileptique en cours, injection urgente requise.",
    "Confusion aiguë et agitation fébrile chez un patient âgé fragile.",
    "Plaie artérielle profonde avec saignement actif non contrôlé.",
    "Douleur oculaire brutale avec baisse soudaine de l'acuité visuelle.",
    "Obstruction aiguë des voies aériennes avec tirage intercostal sévère.",
    "Ischémie aiguë du membre inférieur droit avec pied froid et pâle.",
    "Vomissements incoercibles avec déshydratation aiguë sévère.",
    "Arrêt cardio-respiratoire récupéré, réanimation immédiate en cours.",
    "Poussée hypertensive maligne avec douleur thoracique intense.",
    "Sepsis sévère confirmé avec lactates élevés et oligurie.",
    "Suspicion de dissection aortique aiguë, transfert d'urgence absolue.",
]


def load_clinical_triage_dataset(
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[list[str], list[str], list[int], list[int]]:
    """Construit et sépare de façon stratifiée le jeu de données cliniques."""
    texts = _ROUTINE_SAMPLES + _TREATMENT_SAMPLES + _URGENT_SAMPLES
    labels = (
        [0] * len(_ROUTINE_SAMPLES) + [1] * len(_TREATMENT_SAMPLES) + [2] * len(_URGENT_SAMPLES)
    )
    return train_test_split(
        texts,
        labels,
        test_size=test_size,
        random_state=random_state,
        stratify=labels,
    )
