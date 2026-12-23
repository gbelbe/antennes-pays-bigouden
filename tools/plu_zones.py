#!/usr/bin/env python3
"""Toutes les zones du PLU de Plonéour-Lanvern -> antenne-plu-zones.ttl + sources/plu/plu-zones.geojson

Lit sources/plu/gpu/zone-urba-commune.geojson (API Carto IGN, partition DU_29174 : 116 polygones, document en
production au Géoportail de l'urbanisme, version du 2026-03-05). Pour chaque polygone : une ant:ZoneReglementaire avec sa
géométrie (geo:asWKT, lue par ster et par le site, et geo:asGeoJSON), son type (U, AU, A, N), son code de secteur, sa
surface, sa définition (libellé du GPU + chapitre du règlement écrit) et son statut au regard des procédures de 2026.
Les polygones à moins de 500 m du pylône sont déjà dans antenne-reglement.ttl (tools/plu_gpu.py) : ils sont sautés ici.

Usage : python3 -I tools/plu_zones.py "$PWD"       (nécessite shapely)
"""
import json, math, re, sys, warnings
from pathlib import Path
warnings.filterwarnings("ignore", category=DeprecationWarning)
from shapely.geometry import Point, shape, mapping
from shapely.ops import transform
from shapely import wkt as _wkt

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
SRC = ROOT / "sources" / "plu" / "gpu" / "zone-urba-commune.geojson"
CX, CY = -4.274491, 47.874985
KY = 110540.0
KX = 111320.0 * math.cos(math.radians(CY))
PYLONE = Point((-4.273649 - CX) * KX, (47.875099 - CY) * KY)
KEEP_M = 500            # même seuil que tools/plu_gpu.py
TOL_DEG = 1.0e-5        # simplification ~1 m
RA2_CENTRE = (-4.29784, 47.90669)   # route de Tréogat (Kergonda) : STECAL Ai créé par la révision allégée n°2 (polygone de 5 415 m², notice : 5 445 m²)

to_m = lambda g: transform(lambda x, y, z=None: ((x - CX) * KX, (y - CY) * KY), g)

# ── définitions : libellé court, chapitre du règlement écrit (pages du PDF), texte ───────────────────────────
INTRO_U = ("La zone Uh est destinée à l'habitat et aux seules activités compatibles avec l'habitat ; elle correspond à un type "
           "d'urbanisation traditionnel, disposant des équipements collectifs essentiels, et recouvre l'agglomération, la périphérie "
           "de l'agglomération de Pont-l'Abbé et certains espaces urbanisés dispersés.")
D = {
 "Uha": ("Urbain dense — centre bourg", "Chapitre 1, zone Uh, p. 27",
         "Secteur urbain dense, en ordre continu, destiné à l'habitation et aux activités compatibles avec l'habitat : le centre bourg. " + INTRO_U),
 "Uhb": ("Urbain de densité moyenne — périphérie du centre bourg", "Chapitre 1, zone Uh, p. 27",
         "Formes urbaines périphériques du centre bourg et pôle d'habitat de la limite communale avec Pont-l'Abbé (sud-est) : densité moyenne, ordre continu ou discontinu, habitation et activités compatibles. " + INTRO_U),
 "Uhc": ("Urbain aéré — périphérie du bourg et espaces dispersés", "Chapitre 1, zone Uh, p. 27",
         "Formes urbaines périphériques du bourg et dispersées sur le territoire : urbanisation aérée, en ordre discontinu, habitation et activités compatibles avec l'habitat. " + INTRO_U),
 "Ui":  ("Activités (zone Ui)", "Chapitre 4, zone Ui, p. 44",
         "Zone regroupant les activités à caractère principalement industriel, artisanal, commercial et de services dont l'implantation est nécessaire dans une zone spécifique, à l'extérieur des zones d'habitat. Divisée en secteurs Uia, Uib, Uic."),
 "Uia": ("Activités artisanales et de services", "Chapitre 4, zone Ui, p. 44", "Secteur Uia de la zone Ui : zones d'activités à caractère artisanal et de services, à l'extérieur des zones d'habitat."),
 "Uib": ("Activités industrielles, artisanales et de services", "Chapitre 4, zone Ui, p. 44", "Secteur Uib de la zone Ui : zones d'activités à caractère industriel, artisanal et de services, à l'extérieur des zones d'habitat."),
 "Uic": ("Activités commerciales", "Chapitre 4, zone Ui, p. 44", "Secteur Uic de la zone Ui : zones d'activités à caractère commercial, à l'extérieur des zones d'habitat."),
 "UL":  ("Sports, loisirs, camping", "Chapitre 3, zone UL, p. 54", "Zone destinée à recevoir les installations, constructions et équipements publics ou privés de sports, de loisirs, de camping et de caravanage."),
 "1AUhb": ("À urbaniser à court terme — habitat, densité moyenne", "Titre III et chapitre 1, zone 1AUh, p. 62-63",
           "Zone 1AU opérationnelle immédiatement (voies et réseaux en périphérie immédiate), à vocation d'habitat et d'activités compatibles, moyennement dense, en ordre continu ou discontinu. Constructions autorisées lors d'une opération d'aménagement d'ensemble ou au fur et à mesure des équipements internes prévus (PADD, orientations d'aménagement)."),
 "1AUhc": ("À urbaniser à court terme — habitat, faible densité", "Titre III et chapitre 1, zone 1AUh, p. 62-63",
           "Zone 1AU opérationnelle immédiatement, à vocation d'habitat et d'activités compatibles, de densité plus faible, en ordre discontinu. Constructions autorisées lors d'une opération d'ensemble ou au fur et à mesure des équipements internes prévus."),
 "1AUia": ("À urbaniser à court terme — activités artisanales et de services", "Titre III et chapitre 2, zone 1AUi, p. 62 et 75",
           "Zone 1AU d'activités à caractère artisanal ou de services, sans installations génératrices de nuisances incompatibles avec la proximité de zones d'habitat."),
 "1AUib": ("À urbaniser à court terme — activités industrielles, artisanales et de services", "Titre III et chapitre 2, zone 1AUi, p. 62 et 75",
           "Zone 1AU à vocation d'activités économiques à caractère industriel, artisanal et de services."),
 "1AUic": ("À urbaniser à court terme — activités commerciales", "Titre III et chapitre 2, zone 1AUi, p. 62 et 75", "Zone 1AU à vocation d'activités à caractère commercial."),
 "1AUid": ("À urbaniser à court terme — activités de services", "Titre III et chapitre 2, zone 1AUi, p. 62 et 75", "Zone 1AU à vocation d'activités à caractère de services."),
 "1AUL": ("À urbaniser à court terme — sports et loisirs", "Titre III et chapitre 3, zone 1AUL, p. 62 et 85",
          "Zone à urbaniser destinée à recevoir les installations, constructions et équipements publics ou privés de sport et de loisirs."),
 "2AUh": ("À urbaniser à moyen ou long terme — habitat", "Titre III, p. 62-63",
          "Zone 2AU urbanisable à moyen ou long terme : voies et réseaux insuffisants en périphérie immédiate. Son ouverture à l'urbanisation peut être subordonnée à une modification ou à une révision du PLU. Vocation d'habitat et d'activités compatibles avec l'habitat."),
 "2AUib": ("À urbaniser à moyen ou long terme — activités", "Titre III, p. 62-63",
           "Zone 2AU urbanisable à moyen ou long terme (voies et réseaux insuffisants), à vocation d'activités industrielles, artisanales, commerciales ou de services. Ouverture à l'urbanisation subordonnée, le cas échéant, à une modification ou à une révision du PLU."),
 "A":   ("Agricole", "Titre IV, zone A, p. 94",
         "Secteurs de la commune, équipés ou non, à protéger en raison du potentiel agronomique, biologique ou économique des terres agricoles. Seuls sont autorisés les constructions et installations nécessaires aux services publics ou d'intérêt collectif et à l'exploitation agricole. La zone est concernée par un périmètre de protection de captage d'eau potable (annexe du PLU)."),
 "Aa":  ("Agricole — proximité Natura 2000 et étang de Saint-Vio", "Titre IV, zone A, p. 94", "Secteur agricole proche du site Natura 2000 et de l'étang de Saint-Vio, où l'implantation de nouveaux bâtiments d'exploitation agricole est interdite."),
 "Ad2": ("Agricole — Goarem Coz (ancien site de ferrailles)", "Titre IV, zone A, p. 94", "Secteur de Goarem Coz, ancien chantier de stockage et de récupération de ferrailles, soumis à des restrictions d'usage par servitudes conventionnelles avec l'État."),
 "Ad3": ("Agricole — dépôt de déchets inertes", "Titre IV, zone A, p. 94", "Secteur à vocation de dépôt autorisé de déchets inertes (classe 3)."),
 "Ah":  ("Agricole — STECAL d'habitat", "Titre IV, zone A, p. 94", "Secteur de taille et de capacité d'accueil limitées (STECAL) à vocation d'habitat : la construction nouvelle d'habitat dans les espaces restant disponibles peut y être autorisée sous conditions."),
 "Ai":  ("Agricole — STECAL d'activités économiques", "Titre IV, zone A, p. 94", "Secteur de taille et de capacité d'accueil limitées comprenant des activités économiques autres qu'agricoles : la création de nouveaux bâtiments d'activités (hors exploitation agricole) peut y être autorisée."),
 "At":  ("Agricole — STECAL culturel de Kervahut", "Titre IV, zone A, p. 94", "Secteur de taille et de capacité limitées du hameau de Kervahut, destiné au développement d'infrastructures culturelles liées au Fonds de dotation Kervahut (promotion de l'art contemporain)."),
 "N":   ("Naturel et forestier", "Titre V, zone N, p. 105",
         "Terrains naturels et forestiers de la commune, équipés ou non, à protéger en raison de la qualité des sites, des milieux naturels, des paysages et de leur intérêt esthétique, historique ou écologique. Concernée par un périmètre de protection de captage d'eau potable (annexe du PLU) ; certaines zones portent une trame de risque de submersion marine (R.151-34)."),
 "Ne":  ("Naturel — épuration et eaux pluviales", "Titre V, zone N, p. 105", "Secteur destiné aux équipements d'épuration des eaux usées et à la gestion des eaux pluviales."),
 "NL":  ("Naturel — sports, loisirs, camping", "Titre V, zone N, p. 105", "Secteur à vocation d'installations et d'équipements légers de sport et de loisirs, ainsi que d'aire naturelle de camping."),
 "Nh":  ("Naturel — hameaux de caractère", "Titre V, zone N, p. 105", "Hameaux de caractère (Le Stang, Languivoa) qui ne peuvent pas accueillir de nouvelle construction."),
}

def family(code):
    if code.startswith(("1AU", "2AU")): return "AU"
    return code[0] if code[0] in "UAN" else "U"
FAM = {"U": ("skt:zone-U", "Zone urbaine (U)"), "AU": ("skt:zone-AU", "Zone à urbaniser (AU)"),
       "A": ("skt:zone-A", "Zone agricole (A)"), "N": ("skt:zone-N", "Zone naturelle (N)")}

# Une sous-classe par type de zone : ster colore la carte et sa légende d'après la classe la plus précise.
CLS = {'skt:zone-A': 'ant:ZoneAgricole', 'skt:zone-N': 'ant:ZoneNaturelle', 'skt:zone-U': 'ant:ZoneUrbaine', 'skt:zone-AU': 'ant:ZoneAUrbaniser', 'skt:zone-humide': 'ant:ZoneHumide', 'skt:ebc': 'ant:EspaceBoiseClasse', 'skt:haie-talus': 'ant:HaieTalus', 'skt:cours-eau': 'ant:CoursEauProtege', 'skt:element-patrimoine-local': 'ant:ElementPatrimoineLocal', 'skt:bande-de-regle': 'ant:BandeDeReglement', 'skt:perimetre-abords': 'ant:PerimetreAbords'}

esc = lambda s: str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
fc = json.loads(SRC.read_text())
feats = []
for f in fc["features"]:
    p = f["properties"]
    g = shape(f["geometry"]).buffer(0)
    code = p["libelle"]
    gm = to_m(g)
    feats.append(dict(p=p, g=g, code=code, fam=family(code), gid=p["gid"], d=int(round(gm.distance(PYLONE))), ha=gm.area / 1e4))
missing = sorted({x["code"] for x in feats} - set(D))
assert not missing, f"codes sans définition : {missing}"

# STECAL Ai créé par la révision allégée n°2 : le polygone Ai le plus proche de Kergonda
ai = [x for x in feats if x["code"] == "Ai"]
ra2 = min(ai, key=lambda x: (x["g"].centroid.x - RA2_CENTRE[0]) ** 2 + (x["g"].centroid.y - RA2_CENTRE[1]) ** 2)
PROC = {ra2["gid"]: ("dos:plu-proc-ra2", "révision allégée n°2 (garage route de Tréogat, 5 445 m²)"),
        next(x for x in feats if x["code"] == "At")["gid"]: ("dos:plu-proc-ra3", "révision allégée n°3 (Kervahut, 5 750 m² environ)")}

o = []
w = o.append
w("""@prefix ant:  <https://kersalous.bzh/ontology/antenne#> .
@prefix dos:  <https://kersalous.bzh/dossier/> .
@prefix skt:  <https://kersalous.bzh/taxonomie/> .
@prefix src:  <https://kersalous.bzh/provenance/> .
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd:  <http://www.w3.org/2001/XMLSchema#> .
@prefix geo:  <http://www.opengis.net/ont/geosparql#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix note: <https://example.org/ontology/kai-internal-knowledge#> .

# Fichier généré par tools/plu_zones.py (ne pas modifier à la main).
# Zonage de tout le PLU de Plonéour-Lanvern (document DU_29174, Géoportail de l'urbanisme, version du 2026-03-05).
# Les polygones à moins de 500 m du pylône sont dans antenne-reglement.ttl (même source, géométrie complète).
# Géométries en WGS84, simplifiées à environ 1 m, en WKT (lu par ster et par le site) et en GeoJSON.

<https://kersalous.bzh/plu-zones> a owl:Ontology ;
    rdfs:label "Antenne — zonage complet du PLU de Plonéour-Lanvern"@fr .

src:plu-zonage-gpu-2026-03 a owl:NamedIndividual, prov:Entity ;
    rdfs:label "Zonage du PLU de Plonéour-Lanvern (Géoportail de l'urbanisme, version du 2026-03-05)"@fr ;
    ant:urlSource "https://apicarto.ign.fr/api/gpu/zone-urba?partition=DU_29174"^^xsd:anyURI ;
    note:note "Document DU_29174, identifiant d'urbanisme 29174_PLU_20260305, statut GPU « production », horodatage 2026-03-30. 116 polygones, Licence Ouverte 2.0. Copie locale : sources/plu/gpu/zone-urba-commune.geojson. Règlement écrit et autres pièces : sources/plu/*.pdf." .

dos:plu-proc-m1 a owl:NamedIndividual, ant:Evenement ;
    rdfs:label "PLU : modification n°1 approuvée (conseil communautaire, 2026-03-05)"@fr ; ant:dateEvenement "2026-03-05"^^xsd:date ;
    prov:wasDerivedFrom src:plu-zonage-gpu-2026-03 ;
    note:note "Prescrite le 1er juillet 2024 (commune), reprise par la CC du Haut Pays Bigouden le 4 mars 2025, projet arrêté le 22 mai 2025. Modifie le règlement écrit ; la notice n'est pas lisible par extraction de texte (sources/plu/29174_20260305_rapport_M1_20260305.pdf) : changements de zonage non relevés." .

dos:plu-proc-ra2 a owl:NamedIndividual, ant:Evenement ;
    rdfs:label "PLU : révision allégée n°2 approuvée (2026-03-05) — STECAL Ai, route de Tréogat"@fr ; ant:dateEvenement "2026-03-05"^^xsd:date ;
    prov:wasDerivedFrom src:plu-zonage-gpu-2026-03 ;
    note:note "Garage situé en zone A près de Kergonda : création d'un secteur Ai (STECAL de 5 445 m²) pour permettre l'extension du bâtiment (au-delà de 250 m²). Projet arrêté le 22 mai 2025, enquête publique du 7 octobre au 5 novembre 2025, approbation le 5 mars 2026. Le secteur figure déjà dans le zonage publié au GPU." .

dos:plu-proc-ra3 a owl:NamedIndividual, ant:Evenement ;
    rdfs:label "PLU : révision allégée n°3 approuvée (2026-03-05) — STECAL At, Kervahut"@fr ; ant:dateEvenement "2026-03-05"^^xsd:date ;
    prov:wasDerivedFrom src:plu-zonage-gpu-2026-03 ;
    note:note "Hameau de Kervahut (retenue du Moulin Neuf), précédemment en zones A et N : création d'un secteur At (STECAL d'environ 5 750 m²) pour un centre d'art contemporain du Fonds de dotation Kervahut, périmètre d'OAP, suppression de l'étoile de changement de destination. Même calendrier que la révision allégée n°2 ; approbation le 5 mars 2026." .

dos:plu-proc-ra1-ra4 a owl:NamedIndividual, ant:Evenement ;
    rdfs:label "PLU : révisions allégées n°1 et n°4 abandonnées (2026-03-05)"@fr ; ant:dateEvenement "2026-03-05"^^xsd:date ;
    prov:wasDerivedFrom src:plu-zonage-gpu-2026-03 ;
    note:note "Abandonnées par délibération du conseil communautaire le 5 mars 2026 : elles ne modifient pas le zonage en vigueur. Objet non relevé (sources/plu/29174_procedure_20260305.pdf)." .

# ═══ Définitions des secteurs (une par code) ═══
""")
for code in sorted({x["code"] for x in feats}, key=lambda c: (family(c), c)):
    lab, ref, txt = D[code]
    fam_id, fam_lab = FAM[family(code)]
    w(f"dos:plu-def-{code.lower()} a owl:NamedIndividual, ant:DefinitionDeZone ;")
    w(f"    rdfs:label \"{esc('Secteur ' + code + ' — ' + lab)}\"@fr ;\n    ant:codeZone \"{code}\" ;\n    ant:typeDeZone {fam_id} ;")
    w(f"    ant:articlePlu \"{esc(ref)}\" ;\n    prov:wasDerivedFrom src:plu-reglement-ecrit-2026-03 ;\n    note:note \"{esc(txt)}\" .\n")

w("# ═══ Zones (116 polygones du GPU, hors ceux à moins de 500 m du pylône) ═══\n")
n_out = n_skip = 0
slug_count = {}
geo_feats = []
for x in sorted(feats, key=lambda x: (x["fam"], x["code"], x["gid"])):
    p, code = x["p"], x["code"]
    lab, ref, txt = D[code]
    fam_id, fam_lab = FAM[x["fam"]]
    gj = mapping(x["g"].simplify(TOL_DEG, preserve_topology=True))
    rnd = lambda c: [round(v, 6) for v in c] if isinstance(c[0], (int, float)) else [rnd(v) for v in c]
    gj = {"type": gj["type"], "coordinates": rnd(json.loads(json.dumps(gj["coordinates"])))}
    gs = shape(gj)
    zid = f"dos:plu-zone-{code.lower()}-{x['gid']}"
    status = "en vigueur"
    proc = PROC.get(x["gid"])
    if proc:
        status = "créée en 2026 (" + proc[1] + ")"
    quirk = ""
    if p["typezone"] not in {"U": {"U"}, "AU": {"AUc", "AUs"}, "A": {"A"}, "N": {"N"}}[x["fam"]]:
        quirk = f" Le GPU range ce polygone sous le type « {p['typezone']} » ; le type retenu ici suit le code du secteur."
    text = (f"Secteur {code} ({lab}). {txt} Surface : {x['ha']:.2f} ha. Statut : {status}. "
            f"Source : zonage du PLU (GPU, {p['idurba']}), règlement écrit {ref}.{quirk}")
    geo_feats.append({"type": "Feature", "geometry": gj, "properties": {
        "id": zid.replace("dos:", ""), "code": code, "type": fam_lab, "typezone_gpu": p["typezone"], "libelle_court": lab,
        "libelle_gpu": p["libelong"], "definition": txt, "surface_ha": round(x["ha"], 3), "statut": status,
        "distance_pylone_m": x["d"], "idurba": p["idurba"], "gid": x["gid"]}})
    if x["d"] <= KEEP_M:
        n_skip += 1
        continue
    n_out += 1
    w(f"{zid} a owl:NamedIndividual, ant:ZoneReglementaire, {CLS[fam_id]} ;")
    w(f"    rdfs:label \"{esc('Zone ' + code + ' — ' + lab)}\"@fr ;")
    w(f"    rdfs:comment \"{esc(p['libelong'])}\"@fr ;")
    w(f"    ant:typeDeZone {fam_id} ;\n    ant:codeZone \"{code}\" ;\n    ant:definiePar dos:plu-def-{code.lower()} ;")
    w(f"    ant:dansLieu dos:commune-ploneour ;\n    ant:distanceProjet {x['d']} ;\n    ant:surfaceHa {x['ha']:.3f} ;")
    w(f"    ant:statutPlu \"{esc(status)}\" ;")
    if proc:
        w(f"    ant:creeParProcedure {proc[0]} ;")
    w(f"    ant:origineGpu \"{esc(p['idurba'])}\" ;")
    w(f"    geo:asWKT \"{_wkt.dumps(gs, rounding_precision=6, trim=True)}\"^^geo:wktLiteral ;")
    w(f"    geo:asGeoJSON \"{esc(json.dumps(gj, separators=(',', ':')))}\"^^geo:geoJSONLiteral ;")
    w(f"    prov:wasDerivedFrom src:plu-zonage-gpu-2026-03 ;\n    note:note \"{esc(text)}\" .\n")

(ROOT / "antenne-plu-zones.ttl").write_text("\n".join(o), encoding="utf-8")
(ROOT / "sources" / "plu" / "plu-zones.geojson").write_text(json.dumps(
    {"type": "FeatureCollection", "name": "PLU Plonéour-Lanvern — zonage (GPU DU_29174, 2026-03-05)", "features": geo_feats},
    ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print("polygones", len(feats), "écrits", n_out, "sautés (déjà dans antenne-reglement.ttl)", n_skip)
print("Ai RA2 :", ra2["gid"], f"{ra2['ha']*1e4:.0f} m2", "; At :", f"{next(x for x in feats if x['code']=='At')['ha']*1e4:.0f} m2")
