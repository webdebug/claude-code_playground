# Grundstück Monsanto – Geodaten-Zusammenfassung

Abruf: 2026-12-08T20:30:42+00:00 (UTC) · NIC **AAA001303314** · INSPIRE-ID `PT.DGT.CP.AAA001303314`

> Automatisch aus amtlichen Diensten erzeugt. Kein Rechts- oder Baurechtsgutachten. CRUS ≠ verbindlicher Baurechtsnachweis; maßgeblich sind der gültige PDM (Regulamento, Planta de Ordenamento, Planta de Condicionantes) und eine Auskunft der Câmara Municipal (z. B. Pedido de Informação Prévia, PIP).

## Kernbefunde (automatisch, nur Überschneidungen mit dem Katasterpolygon)

- **Planungsrecht (CRUS)** (`crus`): Solo Rústico | Espaço Agrícola | Espaços Agrícolas - Produção: 1609 m² (18.2 %); Solo Rústico | Espaço Florestal | Espaço Agro-florestal: 7228 m² (81.8 %)
- **RAN** (`ran`): RESERVA AGRÍCOLA NACIONAL | RAN de IDANHA-A-NOVA: 2999 m² (33.9 %)
- **Bodennutzung COS2025** (`cos`): 2.1.1.1 | Culturas temporárias de sequeiro e regadio: 4692 m² (53.1 %); 2.2.3.1 | Olival em copa de baixa densidade: 4146 m² (46.9 %)
- **Bodennutzung COS2023** (`cos2023`): 2.3.2.1 | Mosaicos culturais e parcelares complexos: 8838 m² (100.0 %)
- **Waldbrandgefahr** (`wildfire`): Baixa: 8838 m² (100.0 %)
- **Denkmalschutz ZGP** (`patrimonio_zgp`): Estação Arqueológica Romana de São Lourenço | IIP - imóvel de interesse público: 4729 m² (53.5 %)
- **Denkmäler** (`patrimonio_imovel`): Estação Arqueológica Romana de São Lourenço | IIP - imóvel de interesse público: 2863 m² (32.4 %)
- Ohne Aussage wegen API-Fehler/Unvollständigkeit: `cosc2025`, `osm`

## 1. Grundstück und Validierung

| Prüfung | Ergebnis |
|---|---|
| NIC per API gefunden | 1 Treffer, NIC stimmt: True |
| INSPIRE-ID stimmt | True |
| DICOFRE (administrativeunit) | 050520 (stimmt: True) |
| Amtliche Fläche (areavalue) | 8838.0 m² |
| Geometriefläche EPSG:3763 | 8837.7 m² (Abw. -0.003 %) |
| Umfang | 395.63 m |
| Geometrie gültig / Typ | True / MultiPolygon, 1 Teilfläche(n) |
| BBox-Abweichung zur Vorgabe | 1e-06° |
| GPS-Vorgabe im Polygon | True (Distanz 0.0 m, zum Schwerpunkt 25.96 m) |
| Katasterversion seit | 2023-11-21T00:00:00+00:00 |
| CAOP2025 freguesias |  |
| CAOP2025 municipios |  |

## 2. Planungsrecht, Schutzgebiete, Nutzung (Verschneidung mit dem Katasterpolygon)

| Ebene | Thema | Status | Ergebnis |
|---|---|---|---|
| `crus` | Planungsrecht (CRUS) | Überschneidung | Solo Rústico | Espaço Agrícola | Espaços Agrícolas - Produção: 1609 m² (18.2 %); Solo Rústico | Espaço Florestal | Espaço Agro-florestal: 7228 m² (81.8 %) |
| `ran` | RAN | Überschneidung | RESERVA AGRÍCOLA NACIONAL | RAN de IDANHA-A-NOVA: 2999 m² (33.9 %) |
| `ren` | REN Flächen | keine räumliche Überschneidung | keine Objekte im Umkreis von 300 m; Collection im Concelho-Rechteck befüllt (3 Objekte) |
| `ren_linear` | REN Linien | keine räumliche Überschneidung | keine Objekte im Umkreis von 300 m; Collection im Concelho-Rechteck befüllt (1 Objekte) |
| `cos` | Bodennutzung COS2025 | Überschneidung | 2.1.1.1 | Culturas temporárias de sequeiro e regadio: 4692 m² (53.1 %); 2.2.3.1 | Olival em copa de baixa densidade: 4146 m² (46.9 %) |
| `cos2023` | Bodennutzung COS2023 | Überschneidung | 2.3.2.1 | Mosaicos culturais e parcelares complexos: 8838 m² (100.0 %) |
| `cosc2025` | Bodennutzung konjunkturell 2025 | API-Fehler | Abfrage fehlgeschlagen - KEINE Aussage über Vorhandensein möglich |
| `wildfire` | Waldbrandgefahr | Überschneidung | Baixa: 8838 m² (100.0 %) |
| `sgifr_areas` | SGIFR Flächen | keine räumliche Überschneidung | keine Objekte im Umkreis von 1000 m; Collection im Concelho-Rechteck befüllt (50 Objekte) |
| `sgifr_linhas` | SGIFR Linien | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `sgifr_pontos` | SGIFR Punkte | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `natura_zpe` | Natura 2000 ZPE | keine räumliche Überschneidung | keine Objekte im Umkreis von 5000 m; Collection im Concelho-Rechteck befüllt (1 Objekte) |
| `natura_zec` | Natura 2000 ZEC | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `areas_protegidas` | Schutzgebiete | keine räumliche Überschneidung | keine Objekte im Umkreis von 5000 m; Collection im Concelho-Rechteck befüllt (2 Objekte) |
| `arvores_areal` | Bäume öff. Interesse | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `arvores_point` | Bäume öff. Interesse | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `albufeiras` | Stauseen (öff. Gewässer) | keine räumliche Überschneidung | keine Objekte im Umkreis von 3000 m; Collection im Concelho-Rechteck befüllt (4 Objekte) |
| `aquiferos` | Trinkwasserfassungen | keine räumliche Überschneidung | keine Objekte im Umkreis von 3000 m; Collection im Concelho-Rechteck befüllt (3 Objekte) |
| `defesa_militar` | Militär | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `defesa_militar_zonas` | Militär Zonen | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `aeronautica` | Luftfahrt | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `marcos_geod` | Geodätische Marken | keine räumliche Überschneidung | keine Objekte im Umkreis von 1000 m; Collection im Concelho-Rechteck befüllt (172 Objekte) |
| `rede_viaria_srup` | Straßen-Servitut | keine räumliche Überschneidung | nächstes Objekt: Itinerário Complementar (IC) | IC31 in 175 m |
| `rede_eletrica` | Stromnetz (SRUP) | keine räumliche Überschneidung | keine Objekte im Umkreis von 3000 m; Collection im Concelho-Rechteck befüllt (3 Objekte) |
| `rede_ferroviaria` | Bahn | keine Daten verfügbar | Collection enthält im gesamten Concelho-Rechteck keine Objekte - Datenlücke möglich, NICHT als 'keine Auflage' zu werten |
| `estradas` | Straßennetz | keine räumliche Überschneidung | nächstes Objekt: EN239#IC31 in 195 m |
| `linhas_agua` | Gewässer | keine räumliche Überschneidung | nächstes Objekt: UNK in 274 m |
| `curvas_nivel` | Höhenlinien | keine räumliche Überschneidung | nächstes Objekt: 450 in 63 m |
| `cotas` | Höhenpunkte | keine räumliche Überschneidung | keine Objekte im Umkreis von 1000 m; Collection im Concelho-Rechteck befüllt (1099 Objekte) |
| `patrimonio_zep` | Denkmalschutz ZEP | keine räumliche Überschneidung | nächstes Objekt: Castelo e muralhas de Monsanto | -- in 2081 m |
| `patrimonio_zgp` | Denkmalschutz ZGP | Überschneidung | Estação Arqueológica Romana de São Lourenço | IIP - imóvel de interesse público: 4729 m² (53.5 %) |
| `patrimonio_restricoes` | Denkmalschutz Restriktionen | keine räumliche Überschneidung | nächstes Objekt: ZEP do Castelo e muralhas de Monsanto | ZNA (Zona Non Aedificandi) in 2185 m |
| `patrimonio_imovel` | Denkmäler | Überschneidung | Estação Arqueológica Romana de São Lourenço | IIP - imóvel de interesse público: 2863 m² (32.4 %) |
| `arqueologia` | Archäologische Fundstellen | keine räumliche Überschneidung | nächstes Objekt: 56033.0 | Villa in 225 m |
| `icnf_zec` | Natura 2000 ZEC (ICNF) | keine räumliche Überschneidung | keine Objekte im Umkreis von 5000 m (Dienst antwortete fehlerfrei) |
| `icnf_zpe` | Natura 2000 ZPE (ICNF) | keine räumliche Überschneidung | keine Objekte im Umkreis von 5000 m (Dienst antwortete fehlerfrei) |
| `flood_area` | Überschwemmungsgebiete (RL 2007/60/EG) | keine räumliche Überschneidung | keine Objekte im Umkreis von 3000 m (Dienst antwortete fehlerfrei) |
| `flood_risk` | Hochwasser-Risikozonen | keine räumliche Überschneidung | keine Objekte im Umkreis von 3000 m (Dienst antwortete fehlerfrei) |
| `osm` | OSM Wege/Gebäude/Strom (nicht amtlich) | API-Fehler | Overpass nicht erreichbar - keine Aussage |

## 3. PDM Idanha-a-Nova (SNIT-WMS)

**PDM Idanha-a-Nova (Ordenamento/Condicionantes)** – Status: nicht verifiziert. SNIT-WMS publiziert die Plankarten überwiegend als georeferenzierte Raster; GetFeatureInfo liefert ggf. nur Pixel-/Blattinformationen. Auswertung der PNG-Auszüge gegen die Legende im Regulamento erforderlich (visuelle/fachliche Verifikation).

- Planta de Condicionantes - III - Outros Condicionantes: 9 Probepunkte · Auszug: `documents/wms_auszuege/pdm_idanha_Planta_de_Condicionantes_III_Outros_Condicionantes_uebersicht.png`
    - GetFeatureInfo: `IDRASTER=70; IDIGT=73; NAME=Planta de Condicionantes - III - Outros Condicionantes; PRIORITY=4; LEGENDLINK=https://snit-mais.dgterritorio.gov.pt/SNIT/Imagens/PDM/Condicionantes/pdm0505_co_iii_oc_leg.jpg; IMAGENAME=PDM050`
- Planta de Condicionantes - II - RAN: 9 Probepunkte · Auszug: `documents/wms_auszuege/pdm_idanha_Planta_de_Condicionantes_II_RAN_uebersicht.png`
    - GetFeatureInfo: `IDRASTER=3891; IDIGT=73; NAME=Planta de Condicionantes - II - RAN; PRIORITY=3; LEGENDLINK=https://snit-mais.dgterritorio.gov.pt/SNIT/Imagens/PDM/Condicionantes/pdm0505_co_ii_ra_leg.jpg; IMAGENAME=PDM0505_Co_II_RA.tif`
- Planta de Condicionantes - I - REN: 9 Probepunkte · Auszug: `documents/wms_auszuege/pdm_idanha_Planta_de_Condicionantes_I_REN_uebersicht.png`
    - GetFeatureInfo: `IDRASTER=767; IDIGT=73; NAME=Planta de Condicionantes - I - REN; PRIORITY=2; LEGENDLINK=https://snit-mais.dgterritorio.gov.pt/SNIT/Imagens/PDM/Condicionantes/pdm0505_co_i_re_leg.jpg; IMAGENAME=PDM0505_Co_I_RE.tif`
- Planta de Ordenamento: 9 Probepunkte · Auszug: `documents/wms_auszuege/pdm_idanha_Planta_de_Ordenamento_uebersicht.png`
    - GetFeatureInfo: `IDRASTER=338; IDIGT=73; NAME=Planta de Ordenamento; PRIORITY=5; LEGENDLINK=https://snit-mais.dgterritorio.gov.pt/SNIT/Imagens/PDM/Ordenamento/pdm0505_or_leg.jpg; IMAGENAME=PDM0505_Or.tif`
- Limite do IGT: 9 Probepunkte · Auszug: `documents/wms_auszuege/pdm_idanha_Limite_do_IGT_uebersicht.png`
    - GetFeatureInfo: `IDLIMITE=72; IDIGT=73; GEOMETRIA_ORIGEM=CAOPv6; ESCALA_ORIGEM=N/D; SISTEMA_COORDENADAS_ORIGEM=ETRS89-TM06; IDESTADO=2`
**Carta da REN Idanha-a-Nova** – Status: nicht verifiziert. SNIT-WMS publiziert die Plankarten überwiegend als georeferenzierte Raster; GetFeatureInfo liefert ggf. nur Pixel-/Blattinformationen. Auswertung der PNG-Auszüge gegen die Legende im Regulamento erforderlich (visuelle/fachliche Verifikation).

- Carta da REN - Idanha-a-Nova - Folha 9: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 8: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 7 - AB: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 7: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 6: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 5: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 4: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 3: 9 Probepunkte
- Carta da REN - Idanha-a-Nova - Folha 2: 9 Probepunkte · Auszug: `documents/wms_auszuege/ren_idanha_Carta_da_REN_Idanha_a_Nova_Folha_2_uebersicht.png`
    - GetFeatureInfo: `NAMEREN=Carta da Reserva EcolÃ³gica Nacional - Idanha-a-Nova - Folha 2; DTCC=0505; IDESTADO=1; ANOREN=2017; OBS=Ãrea do municÃ­pio representada por 10 peÃ§as grÃ¡ficas; LINK_LEGEND=https://snit-mais.dgterritorio.gov.pt/`
- Carta da REN - Idanha-a-Nova - Folha 1: 9 Probepunkte

## 4. Gelände (Copernicus GLO-30)

Höhe 438.4–443.8 m (Ø 440.1 m); Neigung Ø 2.9° (5.1 %), P90 5.1°, max 7.2°. Exposition: N 30 %, O 22 %, NO 17 %, SO 13 %, SW 12 %, S 5 %, W 1 %. _Native ~30 m: das Grundstück umfasst nur ~10 native Pixel - nur Indikation_

## 5. Zufahrt / Nachbarparzellen

- AAA001303322: 75279.0 m², gemeinsame Grenze ≈ 136.6 m
- AAA001303315: 14850.0 m², gemeinsame Grenze ≈ 131.4 m
- AAA001303313: 13703.0 m², gemeinsame Grenze ≈ 130.7 m

_Lücken zwischen Parzellen entlang der Nordgrenze entsprechen i.d.R. öffentlichen Wegen (nicht katastriert) - nicht verifiziert_


## 6. Dokumente

- [link_only] clique aqui – http://www.dgterritorio.pt/AcessoSimples/plantas.aspx?CONCNAME=IDANHA-A-NOVA&TI=PDM&IDIGT=73&TP=TODOS
- [link_only] &nbsp; – http://www.dgterritorio.pt/AcessoSimples/plantas.aspx?CONCNAME=IDANHA-A-NOVA&TI=PDM&IDIGT=73&TP=TODOS
- [link_only] clique aqui – http://www.dgterritorio.pt/sistemas_de_informacao/snit/igt_em_vigor__snit_/acesso_simples/
- [ok] Deliberação camarária – documents/pdm/Deliberacao_Camara_REOT_30_05_2022.pdf
- [ok] Abertura do período de discussão pública do Relatório sobre o Estado do Ordenamento do Território (R – documents/pdm/0036400364.pdf
- [ok] Abertura do procedimento de revisão do Plano Diretor Municipal de Idanha-a-Nova – documents/pdm/0015100152.pdf
- [API-Fehler] Deliberação camarária – https://www.idanha.pt/media/4922/deliberacao_camara.pdf
- [ok] Aviso Diário da República – documents/pdm/Aviso_DR.pdf
- [ok] Aviso Diário da República - Discussão Pública – documents/pdm/Aviso_DR_Discusso_Publica.pdf
- [ok] Relatório Regulamento CCDRC – documents/pdm/Relatorio_Regulamento_CCDRC.pdf
- [ok] Relatório Fundamentação CCDRC – documents/pdm/Relatorio_Fundamentacao_CCDRC.pdf
- [ok] Plano Diretor Municipal – documents/pdm/PDM.pdf
- [ok] Alteração ao PDM 2001 – documents/pdm/PDM_1.pdf
- [ok] Alteração ao PDM 2004 – documents/pdm/PDM_2.pdf
- [ok] Alteração do Plano Diretor Municipal de Idanha-a-Nova – documents/pdm/2014_alteracao_PDM.pdf
- [ok] Diploma der Servitut/Restriktion (aus SRUP-Attribut serv_hiperligacao) – documents/srup_diplomas/00520054.pdf
- [ok] Diploma der Servitut/Restriktion (aus SRUP-Attribut serv_hiperligacao) – documents/srup_diplomas/RCM_43_1994.pdf
- [ok] Diploma der Servitut/Restriktion (aus SRUP-Attribut serv_hiperligacao) – documents/srup_diplomas/DL_124_2006.pdf

## 7. Fehler, Lücken, offene Punkte

7 protokollierte Fehler/Hinweise, siehe `errors.json`.

- api_fehler · DGT OGC API / COSc2025 · HTTP 400 · {
    "code":"NoApplicableCode",
    "type":"NoApplicableCode",
    "description":"Invalid provider type"
}
- api_fehler · DGT OGC API Maps / ortos2025-rgb · HTTP 500 · {
    "code":"NoApplicableCode",
    "type":"NoApplicableCode",
    "description":"query error (check logs)"
}
- api_fehler · DGT OGC API Maps / ortos2018-rgb · HTTP 500 · {
    "code":"NoApplicableCode",
    "type":"NoApplicableCode",
    "description":"query error (check logs)"
}
- api_fehler · OSM Overpass / highway/building/power · HTTP None · ConnectionError: HTTPSConnectionPool(host='overpass-api.de', port=443): Max retries exceeded with url: /api/interpreter?data=%5Bout%3Ajson%5
- api_fehler · Câmara Municipal de Idanha-a-Nova - Seite PDM / document · HTTP None · ProxyError: HTTPSConnectionPool(host='www.idanha.pt', port=443): Max retries exceeded with url: /media/4922/deliberacao_camara.pdf (Caused b
- api_fehler · SNIC / root · HTTP 403 · <!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">
<html xmlns="http://www.w3.or
- api_fehler · BUPI / root · HTTP 403 · <!DOCTYPE html>
<html>
	<head>
	</head>
	<body>
		<object type="image/svg+xml" data="https://buphubstashdner002.blob.core.windows.net/bupi/i

### Methodik

- Polygon per `nationalcadastralreference` aus `cadastro` (DGT OGC API), Verschneidung in EPSG:3763.
- Pro Ebene werden Polygone derselben Klasse vor der Flächenberechnung vereinigt (keine Doppelzählung innerhalb einer Klasse); zusätzlich wird die Vereinigungsfläche aller Klassen einer Ebene ausgewiesen.
- Statuswerte: *Überschneidung*, *keine räumliche Überschneidung* (Dienst ok, Daten im Gebiet vorhanden), *keine Daten verfügbar* (Collection im Concelho leer/fehlend – Datenlücke möglich), *API-Fehler* (keine Aussage), *unvollständige Daten*, *nicht verifiziert* (z. B. Raster-WMS).
- Aus API-Fehlern oder fehlenden Daten wird **nie** auf das Fehlen einer Auflage geschlossen.
