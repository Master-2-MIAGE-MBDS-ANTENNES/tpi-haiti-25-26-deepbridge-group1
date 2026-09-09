// Support de soutenance DeepBridge — générateur.
//
//   NODE_PATH=$(npm root -g) node docs/soutenance/build.js
//
// Ce fichier est la SOURCE ; docs/soutenance-deepbridge.pptx en est le produit, au
// même titre que les PDF de docs/. Le .pptx est tout de même versionné : c'est un
// livrable, et un correcteur ne doit pas avoir à installer Node pour l'ouvrir.
//
// Les deux schémas viennent de figures.py, qui les dessine en fond transparent.
// Ils sont en bleu nuit : ils ne peuvent aller que sur une diapositive claire.

const pptxgen = require("pptxgenjs");
const path = require("path");

// ── Palette ──────────────────────────────────────────────────────────────────
//
// Choisie pour le sujet et non par défaut : bleu nuit d'un scanner, rouge artériel
// pour les chiffres qui comptent, acier pour ce qui soutient sans crier. Le rouge
// est rare — il ne sert qu'aux nombres et aux mises en garde.
const NAVY = "0F2233";
const CREAM = "F5F2ED";
const WHITE = "FFFFFF";
const RED = "B5392F";
const STEEL = "5B7B8C";
const INK = "16242F";
const MUTED = "6E7F8B";
// Le gris acier passe mal sur le bleu nuit : les légendes y prennent un ton plus clair.
const CLAIR = "AEC2CD";
const RULE = "D8D2C8";

const TITRE = "Georgia";
const CORPS = "Calibri";

const FIG = path.join(__dirname, "figures");

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10" × 5.625"
pres.author = "Pierre Robentz Cassion · Ismael Romelus · Carlory Eliantus";
pres.title = "Conception et développement de DeepBridge — Soutenance";

let numero = 0;

// ── Gabarits ─────────────────────────────────────────────────────────────────

// Le motif répété du support : un bandeau rouge sur le bord gauche. Il tient lieu
// de signature visuelle sans jamais souligner un titre — le trait sous le titre est
// la marque des supports engendrés à la va-vite.
function bandeau(slide, couleur = RED) {
  slide.addShape(pres.shapes.RECTANGLE, {
    x: 0, y: 0, w: 0.1, h: 5.625, fill: { color: couleur }, line: { width: 0 },
  });
}

function pied(slide, sombre = false) {
  numero += 1;
  slide.addText(String(numero), {
    x: 8.95, y: 5.06, w: 0.5, h: 0.28, margin: 0,
    fontSize: 10, fontFace: CORPS, color: sombre ? CLAIR : MUTED, align: "right",
  });
}

function diapoClaire(titre, chapeau) {
  const slide = pres.addSlide();
  slide.background = { color: CREAM };
  bandeau(slide);
  if (titre) {
    slide.addText(titre, {
      x: 0.55, y: 0.3, w: 8.9, h: 0.68, margin: 0,
      fontSize: 30, fontFace: TITRE, bold: true, color: INK, valign: "top",
    });
  }
  if (chapeau) {
    slide.addText(chapeau, {
      x: 0.55, y: 1.03, w: 8.9, h: 0.4, margin: 0,
      fontSize: 14, fontFace: CORPS, color: MUTED, italic: true, valign: "top",
    });
  }
  pied(slide);
  return slide;
}

function diapoSombre(titre) {
  const slide = pres.addSlide();
  slide.background = { color: NAVY };
  bandeau(slide);
  if (titre) {
    slide.addText(titre, {
      x: 0.55, y: 0.3, w: 8.9, h: 0.68, margin: 0,
      fontSize: 30, fontFace: TITRE, bold: true, color: CREAM, valign: "top",
    });
  }
  pied(slide, true);
  return slide;
}

// Une carte : le conteneur de base des grilles et des colonnes.
function carte(slide, o) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x: o.x, y: o.y, w: o.w, h: o.h, rectRadius: 0.06,
    fill: { color: o.fill || WHITE },
    line: { color: o.bord || RULE, width: 1 },
    shadow: o.plat ? undefined
      : { type: "outer", color: "000000", blur: 8, offset: 2, angle: 90, opacity: 0.07 },
  });
}

// Un chiffre qui porte : c'est là que va le rouge.
function chiffre(slide, o) {
  slide.addText(o.valeur, {
    x: o.x, y: o.y, w: o.w, h: o.hv || 0.72, margin: 0,
    fontSize: o.taille || 40, fontFace: TITRE, bold: true,
    color: o.couleur || RED, align: o.align || "left", valign: "bottom",
  });
  slide.addText(o.libelle, {
    x: o.x, y: o.y + (o.hv || 0.72) + 0.04, w: o.w, h: o.hl || 0.55, margin: 0,
    fontSize: o.tailleLibelle || 12, fontFace: CORPS,
    color: o.couleurLibelle || MUTED, align: o.align || "left", valign: "top",
  });
}

function puces(slide, lignes, o) {
  slide.addText(
    lignes.map((l, i) => ({
      text: l,
      options: { bullet: { indent: 12 }, breakLine: i < lignes.length - 1 },
    })),
    {
      x: o.x, y: o.y, w: o.w, h: o.h, margin: 0,
      fontSize: o.taille || 13.5, fontFace: CORPS, color: o.couleur || INK,
      lineSpacingMultiple: 1.25, valign: "top",
    }
  );
}

// ── 1. Couverture ────────────────────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.background = { color: NAVY };
  bandeau(s);

  // Motif : un anneau largement débordant, évocation du vaisseau en coupe.
  s.addShape(pres.shapes.OVAL, {
    x: 6.9, y: -1.35, w: 5.2, h: 5.2,
    fill: { color: NAVY }, line: { color: RED, width: 2.5 },
  });
  s.addShape(pres.shapes.OVAL, {
    x: 7.75, y: -0.5, w: 3.5, h: 3.5,
    fill: { color: NAVY }, line: { color: STEEL, width: 1.2 },
  });

  s.addText("UNIVERSITÉ CÔTE D'AZUR   ·   MASTER 2 MIAGE MBDS, ANTENNE HAÏTI", {
    x: 0.75, y: 0.6, w: 7.5, h: 0.3, margin: 0,
    fontSize: 10.5, fontFace: CORPS, color: STEEL, charSpacing: 1.5,
  });

  s.addText("DeepBridge", {
    x: 0.72, y: 1.35, w: 7.5, h: 1.0, margin: 0,
    fontSize: 54, fontFace: TITRE, bold: true, color: WHITE, valign: "middle",
  });
  s.addText("Une plateforme d'aide à la mesure de la sténose carotidienne\net à l'analyse des données cliniques", {
    x: 0.75, y: 2.38, w: 6.6, h: 0.9, margin: 0,
    fontSize: 15, fontFace: CORPS, color: "C4D0D8", lineSpacingMultiple: 1.2,
  });

  s.addShape(pres.shapes.RECTANGLE, {
    x: 0.75, y: 3.56, w: 1.5, h: 0.045, fill: { color: RED }, line: { width: 0 },
  });

  s.addText("Pierre Robentz Cassion   ·   Ismael Romelus   ·   Carlory Eliantus", {
    x: 0.75, y: 3.9, w: 7.0, h: 0.32, margin: 0,
    fontSize: 14, fontFace: CORPS, color: WHITE,
  });
  s.addText([
    { text: "Encadrant : ", options: { color: STEEL } },
    { text: "Gregory Galli", options: { color: "C4D0D8", bold: true } },
  ], {
    x: 0.75, y: 4.34, w: 7.0, h: 0.3, margin: 0, fontSize: 12.5, fontFace: CORPS,
  });
  s.addText("Année universitaire 2025-2026   ·   8 septembre 2026", {
    x: 0.75, y: 4.78, w: 7.0, h: 0.3, margin: 0,
    fontSize: 11, fontFace: CORPS, color: STEEL,
  });
  numero += 1;
}

// ── 2. Le problème clinique ──────────────────────────────────────────────────
{
  const s = diapoClaire("La sténose carotidienne",
    "Un rétrécissement de l'artère qui irrigue le cerveau, causé par une plaque d'athérome.");

  const blocs = [
    ["Le rétrécissement", "Une plaque se dépose à la bifurcation carotidienne et réduit le calibre du vaisseau."],
    ["Le risque", "Au-delà d'un certain degré, la sténose expose à l'accident vasculaire cérébral."],
    ["La décision", "Passé ce seuil, l'ablation chirurgicale de la plaque devient bénéfique."],
  ];
  blocs.forEach(([titre, corps], i) => {
    const x = 0.55 + i * 3.05;
    carte(s, { x, y: 1.6, w: 2.8, h: 1.85 });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.22, y: 1.82, w: 0.28, h: 0.045, fill: { color: RED }, line: { width: 0 },
    });
    s.addText(titre, {
      x: x + 0.22, y: 1.98, w: 2.36, h: 0.32, margin: 0,
      fontSize: 15, fontFace: TITRE, bold: true, color: INK,
    });
    s.addText(corps, {
      x: x + 0.22, y: 2.36, w: 2.36, h: 0.95, margin: 0,
      fontSize: 12, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.15, valign: "top",
    });
  });

  carte(s, { x: 0.55, y: 3.75, w: 8.9, h: 1.15, fill: NAVY, bord: NAVY, plat: true });
  s.addText([
    { text: "Ce seuil n'est pas une appréciation.", options: { bold: true, color: WHITE } },
    { text: "  Il vient d'un essai contrôlé qui a fixé du même coup la méthode de mesure — le NASCET — et l'indication opératoire.", options: { color: "C4D0D8" } },
  ], {
    x: 0.85, y: 3.95, w: 6.2, h: 0.75, margin: 0,
    fontSize: 13.5, fontFace: CORPS, lineSpacingMultiple: 1.15, valign: "middle",
  });
  chiffre(s, {
    x: 7.2, y: 3.86, w: 2.0, valeur: "1991", libelle: "NEJM, essai NASCET",
    taille: 34, hv: 0.55, couleur: WHITE, couleurLibelle: CLAIR, align: "right",
  });
}

// ── 3. Ce que l'on mesure ────────────────────────────────────────────────────
{
  const s = diapoClaire("Toute la décision tient à un chiffre",
    "De combien l'artère est-elle rétrécie ? Trois diamètres, pris à trois endroits du vaisseau.");

  s.addImage({ path: path.join(FIG, "diametres.png"), x: 0.5, y: 1.35, w: 3.5, h: 3.73 });

  carte(s, { x: 4.35, y: 1.5, w: 5.1, h: 1.5 });
  s.addText("NASCET = (1 − D_sténose / D_distal) × 100", {
    x: 4.6, y: 1.74, w: 4.6, h: 0.34, margin: 0,
    fontSize: 12.5, fontFace: "Consolas", bold: true, color: INK,
  });
  s.addText("ECST   = (1 − D_sténose / D_bulbe)  × 100", {
    x: 4.6, y: 2.16, w: 4.6, h: 0.34, margin: 0,
    fontSize: 12.5, fontFace: "Consolas", bold: true, color: STEEL,
  });
  s.addText("Un rapport de deux longueurs, en millimètres — jamais en pixels.", {
    x: 4.6, y: 2.6, w: 4.6, h: 0.3, margin: 0,
    fontSize: 11.5, fontFace: CORPS, italic: true, color: STEEL,
  });

  const grad = [["< 50 %", "mild", MUTED], ["50 – 69 %", "moderate", STEEL], ["≥ 70 %", "severe", RED]];
  grad.forEach(([seuil, nom, couleur], i) => {
    const x = 4.35 + i * 1.78;
    carte(s, { x, y: 3.2, w: 1.5, h: 1.0, plat: true });
    s.addText(seuil, {
      x, y: 3.34, w: 1.5, h: 0.34, margin: 0,
      fontSize: 15, fontFace: TITRE, bold: true, color: couleur, align: "center",
    });
    s.addText(nom, {
      x, y: 3.72, w: 1.5, h: 0.3, margin: 0,
      fontSize: 12, fontFace: CORPS, color: MUTED, align: "center",
    });
  });

  s.addText("Seuil de recommandation chirurgicale : NASCET ≥ 50 %. Ces seuils sont des décisions cliniques — ils restent à valider par le médecin.", {
    x: 4.35, y: 4.4, w: 5.1, h: 0.62, margin: 0,
    fontSize: 11, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.15, valign: "top",
  });
}

// ── 4. Les cinq items du sujet ───────────────────────────────────────────────
{
  const s = diapoClaire("Le sujet, et ce que le corpus en a fait",
    "Trois demandes, dont la deuxième en compte trois — cinq travaux. Deux ont été réduits par le corpus, non par choix.");

  const items = [
    ["1", "Plateforme d'imageries médicales", "recevoir, stocker et servir des séries DICOM", "livré", STEEL],
    ["2a", "Catégorisation pré-op / post-op", "148 des 149 scanners précèdent l'intervention", "sans objet", RED],
    ["2b", "Complications ↔ morphologie", "l'item central — débloqué par la jointure CODES", "livré", STEEL],
    ["2c", "Prédiction des complications", "le titre du sujet — 12 événements liés, 87 côté clinique", "non commencé", RED],
    ["3", "Assistance au diagnostic", "mesure lisible, refus motivé, correction au clic", "livré", STEEL],
  ];

  items.forEach(([n, titre, detail, statut, couleur], i) => {
    const y = 1.52 + i * 0.72;
    carte(s, { x: 0.55, y, w: 8.9, h: 0.62, plat: true });
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.55, y, w: 0.055, h: 0.62, fill: { color: couleur }, line: { width: 0 },
    });
    s.addText(n, {
      x: 0.75, y, w: 0.4, h: 0.62, margin: 0,
      fontSize: 20, fontFace: TITRE, bold: true, color: couleur, valign: "middle",
    });
    s.addText(titre, {
      x: 1.2, y, w: 3.5, h: 0.62, margin: 0,
      fontSize: 13.5, fontFace: CORPS, bold: true, color: INK, valign: "middle",
    });
    s.addText(detail, {
      x: 4.75, y, w: 3.1, h: 0.62, margin: 0,
      fontSize: 11.5, fontFace: CORPS, color: MUTED, valign: "middle",
    });
    s.addText(statut, {
      x: 8.0, y, w: 1.3, h: 0.62, margin: 0,
      fontSize: 11, fontFace: CORPS, bold: true, color: couleur, valign: "middle",
    });
  });
}

// ── 5. Organisation ──────────────────────────────────────────────────────────
{
  const s = diapoClaire("Organisation",
    "Trois personnes, du 11 août au 8 septembre 2026. Chacun décrit la couche qu'il a effectivement portée.");

  const membres = [
    ["Pierre Robentz Cassion", "ML, imagerie,\nintégration, documentation"],
    ["Ismael Romelus", "Frontend Next.js,\nvisionneuse DICOM"],
    ["Carlory Eliantus", "Backend .NET,\narchitecture hexagonale"],
  ];
  membres.forEach(([nom, role], i) => {
    const x = 0.55 + i * 3.05;
    carte(s, { x, y: 1.65, w: 2.8, h: 1.35 });
    s.addText(nom, {
      x: x + 0.2, y: 1.82, w: 2.4, h: 0.34, margin: 0,
      fontSize: 13.5, fontFace: TITRE, bold: true, color: INK,
    });
    s.addText(role, {
      x: x + 0.2, y: 2.2, w: 2.4, h: 0.68, margin: 0,
      fontSize: 11.5, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.15,
    });
  });

  carte(s, { x: 0.55, y: 3.28, w: 4.31, h: 1.62 });
  [["4", "semaines"], ["5", "items du sujet"], ["20", "contrôles"]]
    .forEach(([v, l], i) => {
      chiffre(s, {
        x: 0.78 + i * 1.32, y: 3.52, w: 1.2, valeur: v, libelle: l,
        taille: 30, hv: 0.58, tailleLibelle: 11,
      });
    });
  s.addText("Une branche et une relecture par sujet.", {
    x: 0.78, y: 4.42, w: 3.9, h: 0.34, margin: 0,
    fontSize: 11, fontFace: CORPS, italic: true, color: MUTED,
  });

  carte(s, { x: 5.14, y: 3.28, w: 4.31, h: 1.62, fill: NAVY, bord: NAVY, plat: true });
  s.addText("La méthode", {
    x: 5.39, y: 3.44, w: 3.81, h: 0.3, margin: 0,
    fontSize: 13, fontFace: TITRE, bold: true, color: WHITE,
  });
  puces(s, [
    "Les .md sont la source ; les PDF en dérivent",
    "Chaque décision porte la condition qui la ferait changer",
    "Identifiants en anglais, prose en français",
  ], { x: 5.39, y: 3.8, w: 3.81, h: 1.0, taille: 11, couleur: CLAIR });
}

// ── 6. État de l'art ─────────────────────────────────────────────────────────
{
  const s = diapoClaire("Cinq ans de promotions, huit dépôts",
    "Ouverts et lus le 19 août 2026. Deux tentatives réelles de segmentation en cinq ans.");

  const lignes = [
    [{ text: "Année", options: { bold: true, color: WHITE, fill: { color: NAVY } } },
     { text: "Ce que contient le dépôt", options: { bold: true, color: WHITE, fill: { color: NAVY } } },
     { text: "Segmentation", options: { bold: true, color: WHITE, fill: { color: NAVY }, align: "center" } }],
    ["2020–2021", "script de visualisation, rapport PDF", { text: "aucune", options: { align: "center", color: MUTED } }],
    ["2021–2022", "une série DICOM patient, et rien d'autre", { text: "aucune", options: { align: "center", color: MUTED } }],
    ["2022–2023", "tri et organisation des DICOM", { text: "aucune", options: { align: "center", color: MUTED } }],
    ["2023–2024", "trois classes Python, méthodes vides", { text: "aucune", options: { align: "center", color: MUTED } }],
    ["2024–2025 G1", "viewer C#/CUDA, YOLOv8, U-Net 2D", { text: "oui", options: { align: "center", color: RED, bold: true } }],
    ["2024–2025 G2", "viewer DICOM C#", { text: "aucune", options: { align: "center", color: MUTED } }],
    ["2024–2025 G3", "U-Net de G1, API Flask, % de sténose", { text: "oui", options: { align: "center", color: RED, bold: true } }],
    ["2024–2025 G4", "viewer C#, Random Forest en ONNX", { text: "aucune", options: { align: "center", color: MUTED } }],
  ];
  s.addTable(lignes, {
    x: 0.55, y: 1.55, w: 6.7, colW: [1.35, 4.05, 1.3],
    fontSize: 10.5, fontFace: CORPS, color: INK,
    border: { pt: 0.5, color: RULE }, fill: { color: WHITE },
    rowH: 0.32, valign: "middle",
  });

  carte(s, { x: 7.55, y: 1.55, w: 1.9, h: 1.5, fill: NAVY, bord: NAVY, plat: true });
  chiffre(s, {
    x: 7.55, y: 1.68, w: 1.9, valeur: "2 / 8", libelle: "dépôts portant\nune segmentation",
    taille: 32, hv: 0.62, couleur: WHITE, couleurLibelle: CLAIR, align: "center",
  });

  carte(s, { x: 7.55, y: 3.33, w: 1.9, h: 1.57, plat: true });
  s.addText("Aucune n'a produit un NASCET exploitable — et les raisons sont lisibles dans leur code.", {
    x: 7.72, y: 3.5, w: 1.56, h: 1.25, margin: 0,
    fontSize: 11, fontFace: CORPS, color: INK, italic: true, lineSpacingMultiple: 1.2,
  });
}

// ── 7. Pourquoi le 2D ne peut pas aboutir ────────────────────────────────────
{
  const s = diapoClaire("Pourquoi le 2D ne suffit pas",
    "Six causes relevées dans le code des promotions précédentes. La sixième n'est pas corrigeable dans ce cadre.");

  const causes = [
    ["Pas d'unité physique", "des aires en pixels² ne deviennent pas des millimètres"],
    ["Unités Hounsfield jetées", "CLAHE et gamma effacent le signal du produit de contraste"],
    ["Coupes triées par nom de fichier", "le nom ne porte pas l'ordre anatomique"],
    ["Côtés pris à l'écran", "la convention d'affichage inverse gauche et droite"],
    ["La formule n'est pas un NASCET", "elle compare deux aires d'une même coupe"],
    ["« Distal » et « bulbe » n'existent pas", "ce sont des positions le long de l'artère"],
  ];
  causes.forEach(([titre, detail], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = 0.55 + col * 4.62, y = 1.6 + row * 1.16;
    const fatal = i === 5;
    carte(s, { x, y, w: 4.28, h: 0.9, fill: fatal ? NAVY : WHITE, bord: fatal ? NAVY : RULE, plat: fatal });
    s.addText(String(i + 1), {
      x: x + 0.18, y, w: 0.35, h: 0.9, margin: 0,
      fontSize: 17, fontFace: TITRE, bold: true, color: fatal ? RED : STEEL, valign: "middle",
    });
    s.addText(titre, {
      x: x + 0.6, y: y + 0.11, w: 3.5, h: 0.3, margin: 0,
      fontSize: 12.5, fontFace: CORPS, bold: true, color: fatal ? WHITE : INK,
    });
    s.addText(detail, {
      x: x + 0.6, y: y + 0.42, w: 3.5, h: 0.38, margin: 0,
      fontSize: 10.5, fontFace: CORPS, color: fatal ? CLAIR : MUTED,
    });
  });

  s.addText("La sixième impose la méthode : mesurer en 3D, le long du vaisseau.", {
    x: 0.55, y: 5.04, w: 7.9, h: 0.3, margin: 0,
    fontSize: 12, fontFace: CORPS, bold: true, italic: true, color: RED,
  });
}

// ── 8. La chaîne DeepBridge ──────────────────────────────────────────────────
{
  const s = diapoSombre("La chaîne DeepBridge");
  s.addText("Trois étapes. La deuxième est celle qui rend l'ensemble utilisable.", {
    x: 0.55, y: 1.03, w: 8.9, h: 0.36, margin: 0,
    fontSize: 14, fontFace: CORPS, color: CLAIR, italic: true,
  });

  const etapes = [
    ["1", "TotalSegmentator", "Segmente les carotides en 3D sur le volume recadré au cou, sans entraînement ni annotation.", "automatique"],
    ["2", "MedSAM2", "Le médecin clique dans la lumière ; le masque revient, puis se propage aux coupes voisines.", "un clic"],
    ["3", "Ligne centrale, mesure", "Sphère inscrite le long de l'axe, trois diamètres en millimètres, NASCET et ECST.", "calcul"],
  ];
  etapes.forEach(([n, titre, corps, tag], i) => {
    const x = 0.55 + i * 3.06;
    carte(s, { x, y: 1.65, w: 2.78, h: 2.7, fill: CREAM, bord: CREAM, plat: true });
    s.addShape(pres.shapes.OVAL, {
      x: x + 0.22, y: 1.87, w: 0.46, h: 0.46, fill: { color: RED }, line: { width: 0 },
    });
    s.addText(n, {
      x: x + 0.22, y: 1.87, w: 0.46, h: 0.46, margin: 0,
      fontSize: 16, fontFace: TITRE, bold: true, color: WHITE, align: "center", valign: "middle",
    });
    s.addText(tag.toUpperCase(), {
      x: x + 0.8, y: 1.95, w: 1.8, h: 0.3, margin: 0,
      fontSize: 9.5, fontFace: CORPS, color: STEEL, charSpacing: 1.2, valign: "middle",
    });
    s.addText(titre, {
      x: x + 0.22, y: 2.48, w: 2.34, h: 0.72, margin: 0,
      fontSize: 16, fontFace: TITRE, bold: true, color: INK, valign: "top",
    });
    s.addText(corps, {
      x: x + 0.22, y: 3.26, w: 2.34, h: 1.0, margin: 0,
      fontSize: 11.5, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.2, valign: "top",
    });
    if (i < 2) {
      s.addText("→", {
        x: x + 2.79, y: 2.85, w: 0.27, h: 0.4, margin: 0,
        fontSize: 20, fontFace: CORPS, bold: true, color: RED, align: "center", valign: "middle",
      });
    }
  });

  s.addText("Le système rend au médecin la décision, pas le tracé.", {
    x: 0.55, y: 4.62, w: 8.9, h: 0.36, margin: 0,
    fontSize: 14, fontFace: TITRE, bold: true, color: WHITE,
  });
}

// ── 9. Étape 1 — TotalSegmentator ────────────────────────────────────────────
{
  const s = diapoClaire("Étape 1 — une annotation, et ses trous",
    "TotalSegmentator segmente 117 structures anatomiques en 3D, sans entraînement. Le masque est exploitable, mais incomplet.");

  carte(s, { x: 0.55, y: 1.62, w: 4.5, h: 1.5 });
  s.addText("Pourquoi le masque se rompt", {
    x: 0.78, y: 1.8, w: 4.05, h: 0.3, margin: 0,
    fontSize: 13, fontFace: TITRE, bold: true, color: INK,
  });
  s.addText("La carotide primitive et la carotide interne viennent de deux tâches distinctes, entraînées séparément à deux résolutions — 1,5 mm et 0,75 mm. Rien ne garantit qu'elles se rejoignent.", {
    x: 0.78, y: 2.14, w: 4.05, h: 0.85, margin: 0,
    fontSize: 11.5, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.18, valign: "top",
  });

  carte(s, { x: 0.55, y: 3.4, w: 4.5, h: 1.5, fill: NAVY, bord: NAVY, plat: true });
  s.addText("Et le trou tombe au pire endroit : la bifurcation est précisément là où siège la plaque. Le masque décroche là où il faut mesurer.", {
    x: 0.8, y: 3.6, w: 4.0, h: 1.1, margin: 0,
    fontSize: 12.5, fontFace: CORPS, color: WHITE, lineSpacingMultiple: 1.2, valign: "middle",
  });

  chiffre(s, {
    x: 5.4, y: 1.75, w: 4.05, valeur: "37 / 54", libelle: "côtés présentant une interruption à la bifurcation",
    taille: 52, hv: 0.85, tailleLibelle: 13,
  });
  chiffre(s, {
    x: 5.4, y: 3.4, w: 1.9, valeur: "1 à 92", libelle: "coupes manquantes", taille: 30, hv: 0.6,
  });
  chiffre(s, {
    x: 7.55, y: 3.4, w: 1.9, valeur: "6 / 60", libelle: "masques vides", taille: 30, hv: 0.6,
  });
}

// ── 10. Étape 2 — MedSAM2 ────────────────────────────────────────────────────
{
  const s = diapoClaire("Étape 2 — un clic dans la lumière",
    "Le médecin repère le décrochage et clique. Il corrige un tracé ; il n'en produit pas un.");

  s.addImage({ path: path.join(FIG, "interruption.png"), x: 0.5, y: 1.5, w: 5.9, h: 3.51 });

  carte(s, { x: 6.6, y: 1.6, w: 2.85, h: 1.3, fill: NAVY, bord: NAVY, plat: true });
  chiffre(s, {
    x: 6.6, y: 1.7, w: 2.85, valeur: "0,75", libelle: "IoU sur les coupes témoins,\ncontre TotalSegmentator",
    taille: 34, hv: 0.58, couleur: WHITE, couleurLibelle: CLAIR, align: "center", tailleLibelle: 10.5,
  });

  carte(s, { x: 6.6, y: 3.18, w: 2.85, h: 1.72 });
  s.addText("Ce que la mesure dit", {
    x: 6.8, y: 3.34, w: 2.45, h: 0.3, margin: 0,
    fontSize: 12.5, fontFace: TITRE, bold: true, color: INK,
  });
  puces(s, [
    "aucune coupe vide dans l'interruption",
    "aire et centre évoluent sans saut",
    "près du trou, c'est la référence qui s'effondre — pas le modèle",
  ], { x: 6.8, y: 3.68, w: 2.45, h: 1.25, taille: 10.5 });
}

// ── 11. La propagation en z ──────────────────────────────────────────────────
{
  const s = diapoClaire("La propagation en z",
    "La profondeur z est traitée comme le temps l'est dans une vidéo — les coupes d'un vaisseau sont les images d'un même objet qui se déforme lentement.");

  const cols = [
    ["Boucle d'invites", "Chaque coupe repart de zéro et ignore que la précédente contenait le même vaisseau.",
     [["14", "gestes"], ["17 px", "saut d'aire"], ["irrégulière", "décroissance"]], false],
    ["Prédicteur vidéo", "SAM2 conserve une mémoire d'une trame à l'autre. Une invite, dix-sept coupes.",
     [["1", "geste"], ["14 px", "saut d'aire"], ["monotone", "décroissance"]], true],
  ];
  cols.forEach(([titre, corps, mesures, retenu], i) => {
    const x = 0.55 + i * 4.55;
    carte(s, { x, y: 1.72, w: 4.35, h: 2.35, fill: retenu ? NAVY : WHITE, bord: retenu ? NAVY : RULE, plat: retenu });
    s.addText(titre, {
      x: x + 0.25, y: 1.88, w: 3.85, h: 0.34, margin: 0,
      fontSize: 15, fontFace: TITRE, bold: true, color: retenu ? WHITE : MUTED,
    });
    s.addText(corps, {
      x: x + 0.25, y: 2.25, w: 3.85, h: 0.6, margin: 0,
      fontSize: 11, fontFace: CORPS, color: retenu ? CLAIR : MUTED, lineSpacingMultiple: 1.15,
    });
    mesures.forEach(([v, l], j) => {
      const cx = x + 0.25 + j * 1.32;
      s.addText(v, {
        x: cx, y: 2.95, w: 1.25, h: 0.42, margin: 0,
        fontSize: v.length > 6 ? 14 : 20, fontFace: TITRE, bold: true,
        color: retenu ? RED : MUTED, valign: "bottom",
      });
      s.addText(l, {
        x: cx, y: 3.42, w: 1.25, h: 0.32, margin: 0,
        fontSize: 9.5, fontFace: CORPS, color: retenu ? CLAIR : MUTED, valign: "top",
      });
    });
  });

  carte(s, { x: 0.55, y: 4.35, w: 4.35, h: 0.7, plat: true });
  s.addText("La boucle écrite à la main aurait produit un moins bon masque, pour plus de travail.", {
    x: 0.77, y: 4.43, w: 3.95, h: 0.54, margin: 0,
    fontSize: 11, fontFace: CORPS, italic: true, color: RED,
    lineSpacingMultiple: 1.15, valign: "middle",
  });

  carte(s, { x: 5.1, y: 4.35, w: 4.35, h: 0.7, plat: true });
  s.addText([
    { text: "Le coût, mesuré : ", options: { bold: true, color: INK } },
    { text: "14,4 s pour 17 coupes ; 2,04 Go de pointe sur la fenêtre maximale de 33. Le délai du client .NET passe de 60 s à 3 minutes.", options: { color: MUTED } },
  ], {
    x: 5.32, y: 4.43, w: 3.95, h: 0.54, margin: 0,
    fontSize: 10.5, fontFace: CORPS, lineSpacingMultiple: 1.15, valign: "middle",
  });
}

// ── 12. Étape 3 — le calcul ──────────────────────────────────────────────────
{
  const s = diapoClaire("Étape 3 — mesurer, et refuser",
    "La ligne centrale est extraite du masque ; en chaque point, le diamètre est celui de la plus grande sphère inscrite dans la lumière.");

  const points = [
    ["En millimètres", "sur la grille native du scanner, jamais en pixels"],
    ["Le long de l'axe", "et non dans les coupes de l'écran"],
    ["Côté par côté", "les côtés viennent des classes anatomiques du modèle"],
  ];
  points.forEach(([titre, detail], i) => {
    const y = 1.62 + i * 0.88;
    carte(s, { x: 0.55, y, w: 4.5, h: 0.62, plat: true });
    s.addShape(pres.shapes.OVAL, {
      x: 0.75, y: y + 0.2, w: 0.22, h: 0.22, fill: { color: RED }, line: { width: 0 },
    });
    s.addText(titre, {
      x: 1.1, y: y + 0.05, w: 3.7, h: 0.28, margin: 0,
      fontSize: 12.5, fontFace: CORPS, bold: true, color: INK,
    });
    s.addText(detail, {
      x: 1.1, y: y + 0.32, w: 3.7, h: 0.26, margin: 0,
      fontSize: 10.5, fontFace: CORPS, color: MUTED,
    });
  });

  carte(s, { x: 0.55, y: 4.26, w: 4.5, h: 0.69, fill: NAVY, bord: NAVY, plat: true });
  s.addText([
    { text: "Et il refuse. ", options: { bold: true, color: WHITE } },
    { text: "Une coupe à moins de 3 mm d'un bord de masque est déclarée non mesurable, motif affiché — plutôt qu'un chiffre rendu au jugé.", options: { color: "C4D0D8" } },
  ], {
    x: 0.8, y: 4.3, w: 4.0, h: 0.56, margin: 0,
    fontSize: 10.5, fontFace: CORPS, lineSpacingMultiple: 1.12, valign: "middle",
  });

  carte(s, { x: 5.35, y: 1.62, w: 4.1, h: 3.33 });
  s.addText("Trois corrections silencieuses", {
    x: 5.6, y: 1.8, w: 3.6, h: 0.3, margin: 0,
    fontSize: 12.5, fontFace: TITRE, bold: true, color: INK,
  });
  s.addText("Aucune ne levait d'erreur ; toutes produisaient des chiffres plausibles et faux.", {
    x: 5.6, y: 2.16, w: 3.6, h: 0.42, margin: 0,
    fontSize: 10.5, fontFace: CORPS, italic: true, color: MUTED, lineSpacingMultiple: 1.1,
  });

  const av = [
    [{ text: "Côté", options: { bold: true, color: WHITE, fill: { color: NAVY } } },
     { text: "Avant", options: { bold: true, color: WHITE, fill: { color: NAVY } } },
     { text: "Après", options: { bold: true, color: WHITE, fill: { color: NAVY } } }],
    ["droite", "NASCET 12,4 %", "NASCET 11 %"],
    ["gauche", { text: "non recevable", options: { color: MUTED } }, { text: "NASCET 59 %", options: { color: RED, bold: true } }],
    ["masque", "coupé au sommet", "216–519 sur 616"],
  ];
  s.addTable(av, {
    x: 5.6, y: 2.65, w: 3.6, colW: [0.85, 1.42, 1.33],
    fontSize: 9.5, fontFace: CORPS, color: INK,
    border: { pt: 0.5, color: RULE }, fill: { color: WHITE }, rowH: 0.3, valign: "middle",
  });
  s.addText("Un côté rejeté comme artefact devient mesurable. Ces corrections suppriment des erreurs mécaniques — elles ne rendent pas la mesure exacte.", {
    x: 5.6, y: 4.05, w: 3.6, h: 0.75, margin: 0,
    fontSize: 10.5, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.15, valign: "top",
  });
}

// ── 13. Ce que cela change pour le médecin ───────────────────────────────────
{
  const s = diapoClaire("Ce que cela change pour le médecin",
    "Le système épargne le tracé, pas la décision — et tout est construit dans cet ordre.");

  const apports = [
    ["Vérifier au lieu de tracer",
     "Les trois positions sont proposées et montrées sur l'image, les diamètres donnés en millimètres. Le médecin contrôle un résultat au lieu de chercher trois repères sur des centaines de coupes."],
    ["Refuser plutôt qu'estimer",
     "Coupe trop proche d'un bord, recadrage qui ne trouve pas les poumons, côté au plancher de résolution : le système dit qu'il ne mesure pas, et pourquoi."],
    ["Un clic pour dix-sept coupes",
     "Le décrochage à la bifurcation se reprend d'un geste au lieu de dix-sept. C'est ce qui rend la correction praticable en consultation."],
  ];
  apports.forEach(([titre, corps], i) => {
    const x = 0.55 + i * 3.05;
    carte(s, { x, y: 1.6, w: 2.8, h: 2.6 });
    s.addShape(pres.shapes.RECTANGLE, {
      x: x + 0.22, y: 1.82, w: 0.28, h: 0.045, fill: { color: RED }, line: { width: 0 },
    });
    s.addText(titre, {
      x: x + 0.22, y: 1.98, w: 2.36, h: 0.5, margin: 0,
      fontSize: 14, fontFace: TITRE, bold: true, color: INK, valign: "top",
    });
    s.addText(corps, {
      x: x + 0.22, y: 2.52, w: 2.36, h: 1.55, margin: 0,
      fontSize: 11, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.18, valign: "top",
    });
  });

  carte(s, { x: 0.55, y: 4.48, w: 8.9, h: 0.6, fill: NAVY, bord: NAVY, plat: true });
  s.addText([
    { text: "Ce que cela ne change pas : ", options: { bold: true, color: WHITE } },
    { text: "ce n'est pas un diagnostic, et rien n'établit que le chiffre soit le bon — le corpus ne contient aucune mesure de référence.", options: { color: CLAIR } },
  ], {
    x: 0.8, y: 4.48, w: 8.4, h: 0.6, margin: 0,
    fontSize: 11, fontFace: CORPS, valign: "middle",
  });
}

// ── 14. Dice et IoU ──────────────────────────────────────────────────────────
{
  const s = diapoClaire("Comment juge-t-on une segmentation ?",
    "Un masque est un ensemble de voxels. Le comparer à une référence, c'est comparer deux ensembles.");

  const formules = [
    ["Coefficient de Dice", "DSC  =  2 |A ∩ B|  /  ( |A| + |B| )", "Le plus répandu en imagerie médicale : indulgent sur les petites structures, et identique au score F1."],
    ["IoU — indice de Jaccard", "IoU  =  |A ∩ B|  /  |A ∪ B|", "Toujours inférieur au Dice. Un IoU de 0,75 vaut un Dice de 0,86 ; un Dice de 0,974 vaut un IoU de 0,949."],
  ];
  formules.forEach(([titre, formule, note], i) => {
    const x = 0.55 + i * 4.55;
    carte(s, { x, y: 1.6, w: 4.35, h: 1.85 });
    s.addText(titre, {
      x: x + 0.25, y: 1.76, w: 3.85, h: 0.3, margin: 0,
      fontSize: 13, fontFace: TITRE, bold: true, color: INK,
    });
    s.addText(formule, {
      x: x + 0.25, y: 2.14, w: 3.85, h: 0.38, margin: 0,
      fontSize: 13, fontFace: "Consolas", bold: true, color: RED,
    });
    s.addText(note, {
      x: x + 0.25, y: 2.6, w: 3.85, h: 0.72, margin: 0,
      fontSize: 11, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.18, valign: "top",
    });
  });

  carte(s, { x: 0.55, y: 3.65, w: 8.9, h: 1.32, fill: NAVY, bord: NAVY, plat: true });
  s.addText("Aucune des deux n'est calculable ici.", {
    x: 0.85, y: 3.82, w: 5.4, h: 0.34, margin: 0,
    fontSize: 15, fontFace: TITRE, bold: true, color: WHITE,
  });
  s.addText("Les deux formules exigent B, une segmentation de référence. Le corpus n'en contient aucune. L'IoU de 0,75 mesure donc un accord entre deux méthodes automatiques — pas une justesse.", {
    x: 0.85, y: 4.2, w: 5.8, h: 0.68, margin: 0,
    fontSize: 11.5, fontFace: CORPS, color: CLAIR, lineSpacingMultiple: 1.18, valign: "top",
  });
  chiffre(s, {
    x: 6.85, y: 3.8, w: 2.4, valeur: "0", libelle: "masque de référence",
    taille: 60, hv: 0.66, couleur: RED, couleurLibelle: CLAIR, align: "center",
  });
}

// ── 14. Le corpus, deux constats ─────────────────────────────────────────────
{
  const s = diapoSombre("Le corpus : deux constats mesurés");
  s.addText("Ils ont façonné le projet plus que n'importe quel choix technique.", {
    x: 0.55, y: 1.03, w: 8.9, h: 0.36, margin: 0,
    fontSize: 14, fontFace: CORPS, color: CLAIR, italic: true,
  });

  carte(s, { x: 0.55, y: 1.62, w: 4.35, h: 2.88, fill: CREAM, bord: CREAM, plat: true });
  s.addText("Négatif — et il ne bougera pas", {
    x: 0.82, y: 1.85, w: 3.8, h: 0.3, margin: 0,
    fontSize: 12, fontFace: CORPS, bold: true, color: RED,
  });
  chiffre(s, { x: 0.82, y: 2.2, w: 3.8, valeur: "138 008", libelle: "en-têtes DICOM lus, un par un", taille: 38, hv: 0.65 });
  s.addText("Aucun masque, aucun contourage, aucun rapport structuré portant un NASCET de radiologue. Ni Dice calculable, ni vérité terrain : tout apprentissage supervisé devrait commencer par produire les étiquettes.", {
    x: 0.82, y: 3.3, w: 3.8, h: 1.3, margin: 0,
    fontSize: 11, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.2, valign: "top",
  });

  carte(s, { x: 5.1, y: 1.62, w: 4.35, h: 2.88, fill: CREAM, bord: CREAM, plat: true });
  s.addText("Négatif — et il ne l'est plus", {
    x: 5.37, y: 1.85, w: 3.8, h: 0.3, margin: 0,
    fontSize: 12, fontFace: CORPS, bold: true, color: STEEL,
  });
  chiffre(s, { x: 5.37, y: 2.2, w: 3.8, valeur: "149 / 150", libelle: "études appariées à leur dossier clinique", taille: 38, hv: 0.65 });
  s.addText("L'appariement par le sexe et les dates plafonnait à 22 %. La clé était dans les données : la 24ᵉ colonne de l'Excel porte le nom du dossier d'étude. Vérifié par deux contrôles indépendants.", {
    x: 5.37, y: 3.3, w: 3.8, h: 1.3, margin: 0,
    fontSize: 11, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.2, valign: "top",
  });
}

// ── 15. Résultats ────────────────────────────────────────────────────────────
{
  const s = diapoClaire("Où en est la chaîne",
    "Du corpus brut à une mesure servie — avec, à chaque étage, ce qui se perd et pourquoi.");

  const entonnoir = [
    ["150", "études du corpus", 8.9],
    ["135", "portent une série TSA, donc mesurables", 8.0],
    ["134", "extraites et passées à la chaîne", 7.95],
    ["122", "en ressortent avec un NASCET", 7.2],
  ];
  entonnoir.forEach(([v, l, w], i) => {
    const y = 1.55 + i * 0.62;
    s.addShape(pres.shapes.RECTANGLE, {
      x: 0.55, y, w: w * 0.55, h: 0.5,
      fill: { color: [STEEL, "4C6B79", "3D5A68", RED][i] }, line: { width: 0 },
    });
    s.addText(v, {
      x: 0.75, y, w: 0.9, h: 0.5, margin: 0,
      fontSize: 17, fontFace: TITRE, bold: true, color: WHITE, valign: "middle",
    });
    s.addText(l, {
      x: 1.7, y, w: 3.6, h: 0.5, margin: 0,
      fontSize: 11.5, fontFace: CORPS, color: WHITE, valign: "middle",
    });
  });
  s.addText("11 en recadrage refusé, 1 sans côté recevable — le refus est une sortie normale, pas un échec silencieux.", {
    x: 0.55, y: 4.15, w: 5.2, h: 0.55, margin: 0,
    fontSize: 11, fontFace: CORPS, italic: true, color: INK, lineSpacingMultiple: 1.15,
  });

  carte(s, { x: 6.15, y: 1.55, w: 3.3, h: 1.5, fill: NAVY, bord: NAVY, plat: true });
  chiffre(s, {
    x: 6.15, y: 1.68, w: 3.3, valeur: "19 / 19", libelle: "contrôles d'intégration au vert\nau dernier relevé, à rejouer",
    taille: 32, hv: 0.6, couleur: WHITE, couleurLibelle: CLAIR, align: "center", tailleLibelle: 10.5,
  });

  carte(s, { x: 6.15, y: 3.33, w: 3.3, h: 1.62 });
  s.addText("Le verrou levé", {
    x: 6.38, y: 3.49, w: 2.85, h: 0.3, margin: 0,
    fontSize: 12.5, fontFace: TITRE, bold: true, color: INK,
  });
  s.addText("La chaîne d'imagerie est entrée dans l'image du worker : les diamètres servis à l'écran proviennent du DICOM. Le bouchon subsiste en repli, jamais silencieux — il s'annonce dans les avertissements.", {
    x: 6.38, y: 3.83, w: 2.85, h: 1.05, margin: 0,
    fontSize: 10.5, fontFace: CORPS, color: MUTED, lineSpacingMultiple: 1.18, valign: "top",
  });
}

// ── 16. Bilan ────────────────────────────────────────────────────────────────
{
  const s = diapoClaire("Bilan", "Ce qui tient, ce qui ne tient pas encore, et dans quel ordre continuer.");

  const colonnes = [
    ["Acquis", STEEL, [
      "Une plateforme qui tourne, chemins vérifiés en marche",
      "Une jointure clinique établie et contrôlée deux fois",
      "122 études mesurées, refus motivé quand il faut",
      "Un état de l'art qui explique, code à l'appui",
    ]],
    ["Non acquis", RED, [
      "Aucune mesure n'est validée — pas de vérité terrain",
      "Lumière ou paroi ? l'hypothèse n'est pas tranchée",
      "Le modèle de prédiction n'est pas commencé",
      "Trois points attendent un arbitrage médical",
    ]],
    ["La suite", INK, [
      "Trancher lumière contre paroi, avec le médecin",
      "Produire les annotations, pseudo-labels corrigés",
      "Entraîner le modèle clinique sur 87 événements",
      "Livrer l'étude morphologie ↔ complications",
    ]],
  ];
  colonnes.forEach(([titre, couleur, lignes], i) => {
    const x = 0.55 + i * 3.05;
    carte(s, { x, y: 1.6, w: 2.8, h: 2.82 });
    s.addShape(pres.shapes.RECTANGLE, {
      x, y: 1.6, w: 2.8, h: 0.08, fill: { color: couleur }, line: { width: 0 },
    });
    s.addText(titre, {
      x: x + 0.22, y: 1.85, w: 2.36, h: 0.34, margin: 0,
      fontSize: 15, fontFace: TITRE, bold: true, color: couleur,
    });
    puces(s, lignes, { x: x + 0.22, y: 2.3, w: 2.36, h: 2.4, taille: 11 });
  });
}

// ── 17. Clôture ──────────────────────────────────────────────────────────────
{
  const s = pres.addSlide();
  s.background = { color: NAVY };
  // Les anneaux d'abord, le bandeau ensuite : celui de gauche est opaque et
  // masquerait le filet rouge sur les deux tiers de sa hauteur.
  s.addShape(pres.shapes.OVAL, {
    x: -2.8, y: 0.75, w: 5.0, h: 5.0,
    fill: { color: NAVY }, line: { color: RED, width: 2.5 },
  });
  s.addShape(pres.shapes.OVAL, {
    x: -2.0, y: 1.55, w: 3.4, h: 3.4,
    fill: { color: NAVY }, line: { color: STEEL, width: 1.2 },
  });
  bandeau(s);

  s.addText("Merci", {
    x: 3.1, y: 1.62, w: 6.35, h: 1.0, margin: 0,
    fontSize: 50, fontFace: TITRE, bold: true, color: WHITE, valign: "middle",
  });
  s.addShape(pres.shapes.RECTANGLE, {
    x: 3.15, y: 2.72, w: 1.5, h: 0.045, fill: { color: RED }, line: { width: 0 },
  });
  s.addText("Questions", {
    x: 3.1, y: 2.94, w: 6.35, h: 0.46, margin: 0,
    fontSize: 26, fontFace: TITRE, color: CREAM, valign: "middle",
  });
  s.addText("Rapport complet, décisions et feuille de route : docs/ du dépôt", {
    x: 3.1, y: 3.62, w: 6.35, h: 0.34, margin: 0,
    fontSize: 12, fontFace: CORPS, color: CLAIR, italic: true,
  });
  numero += 1;
}

const sortie = path.join(__dirname, "..", "soutenance-deepbridge.pptx");
pres.writeFile({ fileName: sortie }).then(() => console.log("écrit :", sortie));
