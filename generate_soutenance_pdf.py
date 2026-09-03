"""
Génère le guide de soutenance DeepBridge en PDF.
Utilise reportlab (disponible dans l'environnement).
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.platypus import ListFlowable, ListItem
import os

OUTPUT = os.path.join(os.path.dirname(__file__), "DeepBridge_Guide_Soutenance.pdf")

# ── Couleurs ──────────────────────────────────────────────────────────────────
BLEU     = colors.HexColor("#1e40af")   # primary
BLEU_L   = colors.HexColor("#3b82f6")   # accent
GRIS_BG  = colors.HexColor("#f1f5f9")   # code bg
GRIS_T   = colors.HexColor("#64748b")   # sub-text
ROUGE    = colors.HexColor("#dc2626")   # warning/danger
VERT     = colors.HexColor("#16a34a")   # success
NOIR     = colors.HexColor("#0f172a")   # body text

# ── Styles ────────────────────────────────────────────────────────────────────
base = getSampleStyleSheet()

def s(name, **kw):
    return ParagraphStyle(name, **kw)

TITRE_COUV = s("TitreCouv", fontName="Helvetica-Bold", fontSize=28,
               textColor=colors.white, alignment=TA_CENTER, spaceAfter=6)
SOUS_COUV  = s("SousCouv",  fontName="Helvetica",      fontSize=14,
               textColor=colors.HexColor("#bfdbfe"), alignment=TA_CENTER, spaceAfter=4)
META_COUV  = s("MetaCouv",  fontName="Helvetica",      fontSize=11,
               textColor=colors.HexColor("#e0f2fe"), alignment=TA_CENTER, spaceAfter=2)

H1  = s("H1",  fontName="Helvetica-Bold",  fontSize=18, textColor=BLEU,
        spaceBefore=18, spaceAfter=8, borderPadding=(0,0,4,0))
H2  = s("H2",  fontName="Helvetica-Bold",  fontSize=13, textColor=BLEU,
        spaceBefore=12, spaceAfter=5)
H3  = s("H3",  fontName="Helvetica-BoldOblique", fontSize=11, textColor=BLEU_L,
        spaceBefore=8, spaceAfter=4)
BODY = s("BODY", fontName="Helvetica", fontSize=10, textColor=NOIR,
         leading=15, spaceAfter=5, alignment=TA_JUSTIFY)
BULL = s("BULL", fontName="Helvetica", fontSize=10, textColor=NOIR,
         leading=14, leftIndent=16, spaceAfter=3)
CODE = s("CODE", fontName="Courier", fontSize=8.5, textColor=NOIR,
         backColor=GRIS_BG, leading=13, leftIndent=10, rightIndent=10,
         spaceBefore=4, spaceAfter=4, borderPadding=6)
CODE_LABEL = s("CodeLabel", fontName="Courier-Bold", fontSize=8, textColor=BLEU_L,
               leading=11)
Q_STYLE = s("Q", fontName="Helvetica-Bold", fontSize=10.5, textColor=BLEU,
            spaceBefore=10, spaceAfter=3)
A_STYLE = s("A", fontName="Helvetica", fontSize=10, textColor=NOIR,
            leading=14, leftIndent=14, spaceAfter=6, alignment=TA_JUSTIFY)

# ── Helpers ───────────────────────────────────────────────────────────────────
def hr(): return HRFlowable(width="100%", thickness=1, color=BLEU_L, spaceAfter=6, spaceBefore=6)
def sp(h=8): return Spacer(1, h)

def h1(t): return Paragraph(t, H1)
def h2(t): return Paragraph(t, H2)
def h3(t): return Paragraph(t, H3)
def p(t):  return Paragraph(t, BODY)
def b(t):  return Paragraph(f"• {t}", BULL)
def code(t):
    # Escape HTML chars, preserve whitespace with <br/> for newlines
    t2 = t.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
    lines = t2.split("\n")
    joined = "<br/>".join(lines)
    return Paragraph(joined, CODE)
def q(n, t): return Paragraph(f"Q{n:02d}. {t}", Q_STYLE)
def a(t):    return Paragraph(t, A_STYLE)

def section_banner(text):
    """Encadré coloré pour titres de section."""
    data = [[Paragraph(text, ParagraphStyle("BannerT", fontName="Helvetica-Bold",
                       fontSize=15, textColor=colors.white, alignment=TA_LEFT))]]
    t = Table(data, colWidths=[17*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), BLEU),
        ("TOPPADDING",    (0,0), (-1,-1), 8),
        ("BOTTOMPADDING", (0,0), (-1,-1), 8),
        ("LEFTPADDING",   (0,0), (-1,-1), 12),
        ("RIGHTPADDING",  (0,0), (-1,-1), 12),
        ("ROUNDEDCORNERS", [4]),
    ]))
    return t

def info_table(rows, col_widths=None):
    """Tableau de définitions bicolonne."""
    if not col_widths:
        col_widths = [5*cm, 12*cm]
    styled_rows = []
    for r in rows:
        styled_rows.append([
            Paragraph(r[0], ParagraphStyle("TH", fontName="Helvetica-Bold", fontSize=9,
                      textColor=colors.white)),
            Paragraph(r[1], ParagraphStyle("TD", fontName="Helvetica", fontSize=9,
                      textColor=NOIR, leading=13))
        ])
    t = Table(styled_rows, colWidths=col_widths)
    ts = TableStyle([
        ("BACKGROUND",    (0,0), (0,-1), BLEU),
        ("BACKGROUND",    (1,0), (1,-1), colors.white),
        ("ROWBACKGROUNDS",(1,0), (1,-1), [colors.white, GRIS_BG]),
        ("GRID",          (0,0), (-1,-1), 0.5, colors.HexColor("#cbd5e1")),
        ("TOPPADDING",    (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING",   (0,0), (-1,-1), 8),
        ("VALIGN",        (0,0), (-1,-1), "TOP"),
    ])
    t.setStyle(ts)
    return t

# ── Contenu ───────────────────────────────────────────────────────────────────

def build_cover():
    bg_data = [[Paragraph("", ParagraphStyle("X"))]]
    bg = Table(bg_data, colWidths=[17*cm], rowHeights=[4*cm])
    bg.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), BLEU),
    ]))

    logo = Paragraph("🏥  DeepBridge", ParagraphStyle("Logo", fontName="Helvetica-Bold",
                     fontSize=32, textColor=colors.white, alignment=TA_CENTER))
    titre = Paragraph("Guide Complet de Soutenance", TITRE_COUV)
    sous = Paragraph("Analyse automatisée des sténoses carotidiennes par deep learning", SOUS_COUV)
    meta = [
        Paragraph("MBDS · Promotion 2025–2026", META_COUV),
        Paragraph("Candidat : Carlory", META_COUV),
        Paragraph("Backend Developer — .NET 10 / ASP.NET Core / PostgreSQL", META_COUV),
    ]

    cover_rows = [[logo], [sp(8)], [titre], [sp(4)], [sous], [sp(20)]] + [[m] for m in meta]
    cover_table = Table(cover_rows, colWidths=[17*cm])
    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), BLEU),
        ("TOPPADDING",    (0,0),(-1,-1),4),
        ("BOTTOMPADDING", (0,0),(-1,-1),4),
        ("LEFTPADDING",   (0,0),(-1,-1),20),
        ("RIGHTPADDING",  (0,0),(-1,-1),20),
    ]))
    return [cover_table, PageBreak()]

def build_toc():
    story = [section_banner("TABLE DES MATIÈRES"), sp(10)]
    toc = [
        ("1", "Vue d'ensemble du projet"),
        ("2", "Architecture hexagonale — Ports & Adapters"),
        ("3", "Couche Domain — Entités et valeurs"),
        ("4", "Couche Application — Use Cases & Ports"),
        ("5", "Couche Infrastructure — Persistance & HTTP"),
        ("6", "Couche API — Endpoints & Middleware"),
        ("7", "Worker ML Python — Segmentation & Mesure"),
        ("8", "Frontend Next.js — Pages & Services"),
        ("9", "Sécurité — Keycloak, JWT, CORS"),
        ("10", "Flux de données complet — A→Z"),
        ("11", "Infrastructure Docker & Déploiement"),
        ("12", "Concepts techniques clés"),
        ("13", "50 Questions & Réponses de Soutenance"),
    ]
    for num, titre in toc:
        story.append(Paragraph(f"  {num}.  {titre}",
            ParagraphStyle("TOC", fontName="Helvetica", fontSize=11,
                           textColor=BLEU, leading=22, leftIndent=10)))
    story.append(PageBreak())
    return story

def build_overview():
    story = [section_banner("1 · VUE D'ENSEMBLE DU PROJET"), sp(6)]

    story += [
        h2("Présentation générale"),
        p("DeepBridge est une plateforme médicale d'aide au diagnostic des sténoses carotidiennes. "
          "Elle automatise la segmentation des artères carotides à partir d'images scanner (DICOM) "
          "et calcule les indices NASCET et ECST, références cliniques mondiales pour décider d'une "
          "intervention chirurgicale."),
        sp(4),
        info_table([
            ("Nom",        "DeepBridge — Diagnostic des Sténoses Carotidiennes"),
            ("Contexte",   "Projet de fin d'études MBDS · Promotion 2025–2026"),
            ("Domaine",    "Imagerie médicale · IA clinique · Angioscanner carotidien"),
            ("Corpus",     "CHU Nice 2020–2021 · 150 études · 651 dossiers chirurgicaux"),
            ("Rôle Carlory","Backend .NET — API REST, persistance, intégration ML, sécurité"),
        ]),
        sp(8),
        h2("Stack technique"),
        info_table([
            ("Backend",      ".NET 10 · ASP.NET Core Minimal APIs · Entity Framework Core · PostgreSQL 17"),
            ("ML Worker",    "Python 3.12 · FastAPI · TotalSegmentator 2.18 · MedSAM2 · nnU-Net"),
            ("Frontend",     "Next.js 14 · TypeScript · React · Cornerstone3D · Tailwind CSS"),
            ("Auth",         "Keycloak 24 · OAuth2 / OIDC · JWT RS256"),
            ("Infra",        "Docker Compose · volumes nommés · bind mounts · Mailpit"),
        ]),
        sp(8),
        h2("NASCET et ECST — formules cliniques"),
        p("Ces deux indices mesurent le degré de sténose d'une carotide à partir de trois diamètres :"),
        b("<b>D_stenosis</b> : diamètre au point le plus étroit"),
        b("<b>D_distal</b> : diamètre sain en aval (référence NASCET)"),
        b("<b>D_bulb</b> : diamètre au bulbe carotidien en amont (référence ECST)"),
        code("NASCET (%) = ( D_distal - D_stenosis ) / D_distal  × 100\n"
             "ECST   (%) = ( D_bulb   - D_stenosis ) / D_bulb    × 100"),
        p("Décision clinique : NASCET ≥ 70% → chirurgie recommandée · 50–69% → décision partagée · "
          "< 50% → surveillance."),
        PageBreak(),
    ]
    return story

def build_architecture():
    story = [section_banner("2 · ARCHITECTURE HEXAGONALE — PORTS & ADAPTERS"), sp(6)]
    story += [
        p("L'application implémente l'architecture hexagonale (Ports & Adapters), variante de la "
          "Clean Architecture. La règle fondamentale : la logique métier ne dépend d'aucune "
          "infrastructure concrète (base de données, HTTP, fichiers). Elle n'en connaît que les "
          "interfaces (Ports)."),
        sp(4),
        h2("Quatre couches"),
        info_table([
            ("Domain",         "Entités pures (Patient, Analysis), Value Objects (StenosisResult), Enums. "
                               "Aucune dépendance externe. Jamais modifié pour des raisons d'infra."),
            ("Application",    "Use Cases (CreateAnalysisUseCase…), Ports (interfaces), DTOs, Validators. "
                               "Orchestre le domain sans I/O direct."),
            ("Infrastructure", "Implémentations concrètes : EF Core, LocalFileStorageService, "
                               "MlWorkerAnalysisEngine, SmtpEmailService. Dépend du domain et de l'application."),
            ("API",            "Endpoints Minimal API, Middleware, JWT auth. Point d'entrée HTTP. "
                               "Dépend de l'application (use cases, DTOs)."),
        ]),
        sp(8),
        h2("Diagramme de dépendances"),
        code("  ┌────────────────────────────────┐\n"
             "  │         API (Endpoints)        │  ← HTTP in\n"
             "  └───────────────┬────────────────┘\n"
             "                  ↓ utilise\n"
             "  ┌───────────────────────────────┐\n"
             "  │    Application (Use Cases)     │\n"
             "  │    Ports (interfaces):         │\n"
             "  │      IPatientRepository        │\n"
             "  │      IAnalysisEngine           │\n"
             "  │      IFileStorageService       │\n"
             "  └───────┬───────────────┬────────┘\n"
             "          ↓               ↓\n"
             "  ┌───────────┐   ┌───────────────────────┐\n"
             "  │  Domain   │   │     Infrastructure    │\n"
             "  │ Entities  │   │ PatientRepository (EF)│\n"
             "  │ Values    │   │ MlWorkerAnalysisEngine│\n"
             "  └───────────┘   │ LocalFileStorage      │\n"
             "                  └───────────────────────┘"),
        sp(6),
        h2("Pourquoi cette architecture ?"),
        b("Testabilité : chaque port peut être mocké — tester CreatePatientUseCase sans BDD."),
        b("Réversibilité : swap LocalFileStorage → S3 = une ligne dans DependencyInjection.cs."),
        b("Isolation des décisions : changer ORM (EF → Dapper) ne touche pas les Use Cases."),
        b("Lisibilité : chaque fichier a une responsabilité unique et déclarée."),
        PageBreak(),
    ]
    return story

def build_domain():
    story = [section_banner("3 · COUCHE DOMAIN — ENTITÉS ET VALEURS"), sp(6)]
    story += [
        h2("3.1 Entité Patient"),
        info_table([
            ("Fichier",    "backend/DeepBridge.Domain/Entities/Patient.cs"),
            ("Rôle",       "Dossier patient : démographie, clinique, facteurs de risque"),
            ("Champs clés","Id (Guid), FirstName, LastName, DateOfBirth, Sex, MedicalRecordNumber, "
                           "Symptomatic, RiskFactors (List<string> → JSON), Notes, Email, CreatedAt, UpdatedAt"),
            ("Factory",    "Patient.Create(…) — constructeur privé, génère GUID et timestamp UTC"),
            ("Update",     "void Update(…) — null = pas de changement, met à jour UpdatedAt"),
            ("Design",     "RiskFactors stocké en JSON (pas text[]) pour portabilité PostgreSQL/SQLite"),
        ]),
        sp(6),
        h2("3.2 Entité Analysis"),
        info_table([
            ("Fichier",    "backend/DeepBridge.Domain/Entities/Analysis.cs"),
            ("Rôle",       "Job d'analyse et ses résultats (mesures + recommandation + erreur)"),
            ("Statuts",    "Pending → Running → Completed | Failed"),
            ("Résultats",  "RightCarotid/LeftCarotid (StenosisResult?), SuccessProbability, "
                           "ComplicationRisk, Recommendation, LlmReport, ErrorMessage"),
            ("Traçabilité","ModelRequested (demandé), ModelUsed (réel), Warnings[] (fallback)"),
            ("Méthodes",   "Create(), MarkRunning(), Complete(…), Fail(msg), MarkPending() (recovery)"),
            ("Chirurgie",  "15 champs chirurgicaux du dataset CHU Nice (InterventionDate, ShuntUsed…)"),
        ]),
        sp(6),
        h2("3.3 Value Object StenosisResult"),
        code("public record StenosisResult(\n"
             "    double DStenosis,     // diamètre au rétrécissement (mm)\n"
             "    double DDistal,       // diamètre sain en aval  (réf. NASCET)\n"
             "    double DBulb,         // diamètre au bulbe       (réf. ECST)\n"
             "    int    NascetPercent, // 0-100\n"
             "    int    EcstPercent,   // 0-100\n"
             "    string Severity       // \"mild\" | \"moderate\" | \"severe\"\n"
             ");"),
        p("Immutable par construction (record C#). Value equality, pas d'identité."),
        sp(6),
        h2("3.4 Enums"),
        info_table([
            ("AnalysisStatus",  "Pending(0) · Running(1) · Completed(2) · Failed(3)"),
            ("ModelVariant",    "Base(0) = TotalSegmentator standard · FineTuned(1) = checkpoint CHU Nice"),
            ("UserRole",        "Admin(0) · Doctor(1)"),
        ]),
        PageBreak(),
    ]
    return story

def build_application():
    story = [section_banner("4 · COUCHE APPLICATION — USE CASES & PORTS"), sp(6)]
    story += [
        h2("4.1 Pattern Use Case"),
        p("Chaque action métier = une classe dédiée, une méthode ExecuteAsync. "
          "Dépendances injectées par constructeur (interfaces uniquement). "
          "Retour : tuple (Result?, Error?) pour éviter les exceptions de contrôle de flux."),
        sp(4),
        h2("4.2 Use Cases implémentés"),
        info_table([
            ("GetPatientsUseCase",      "Recherche paginée de patients (search, skip, limit)"),
            ("CreatePatientUseCase",    "Vérifie unicité MRN → Patient.Create() → persist → (PatientDto?, erreur?)"),
            ("UpdatePatientUseCase",    "Mise à jour partielle (null = inchangé)"),
            ("DeletePatientUseCase",    "Suppression → true si trouvé, false si absent"),
            ("GetAnalysisUseCase",      "Fetch par ID → AnalysisDto? (null = 404)"),
            ("CreateAnalysisUseCase",   "Vérifie patient, vérifie chemin DICOM, Analysis.Create() → persist"),
            ("GetPatientAnalysesUseCase","Liste ordonnée par CreatedAt desc pour un patient"),
        ]),
        sp(6),
        h2("4.3 Ports (interfaces) clés"),
        info_table([
            ("IPatientQueryRepository",    "GetAllAsync(search, skip, limit), GetByIdAsync(id)"),
            ("IPatientCommandRepository",  "AddAsync, UpdateAsync, DeleteAsync"),
            ("IAnalysisQueryRepository",   "GetByIdAsync, GetByPatientIdAsync, GetIncompleteAsync"),
            ("IAnalysisCommandRepository", "AddAsync, UpdateAsync"),
            ("IFileStorageService",        "SaveDicomAsync, SaveDicomSeriesAsync, ExistsAsync, GetDicomAsync"),
            ("IAnalysisEngine",            "AnalyzeAsync(analysisId, patientId, dicomPath, modelVariant) → AnalysisEngineResult"),
            ("IAnalysisQueue",             "Enqueue(analysisId)"),
            ("IDatasetCatalog",            "ListSeriesAsync(), GetSeriesIndexAsync(id), ResolveSlicePath(path)"),
            ("IMaskRevisionRelay",         "SubmitAsync(analysisId, patientId, dicomPath, modelVariant, author, stream, fileName)"),
            ("ISegmentationPrompter",      "PromptAsync(SegmentPromptRequestDto) → SegmentPromptResponseDto"),
            ("ISegmentationStatusProvider","GetStatusAsync() → SegmentationStatusDto"),
            ("IEmailService",              "SendAnalysisCompleteAsync, SendAnalysisFailedAsync"),
        ], col_widths=[5.5*cm, 11.5*cm]),
        PageBreak(),
    ]
    return story

def build_infrastructure():
    story = [section_banner("5 · COUCHE INFRASTRUCTURE"), sp(6)]
    story += [
        h2("5.1 DependencyInjection.cs — principe clé"),
        p("Pattern pour les dépôts (Interface Segregation) :"),
        code("services.AddScoped<PatientRepository>();\n"
             "services.AddScoped<IPatientQueryRepository>(\n"
             "    sp => sp.GetRequiredService<PatientRepository>());\n"
             "services.AddScoped<IPatientCommandRepository>(\n"
             "    sp => sp.GetRequiredService<PatientRepository>());"),
        p("Pattern pour les clients HTTP (évite la perte de BaseAddress) :"),
        code("services.AddHttpClient<MlWorkerAnalysisEngine>(client => {\n"
             "    client.BaseAddress = new Uri(config[\"MlWorker:BaseUrl\"]);\n"
             "    client.Timeout = TimeSpan.FromMinutes(10);\n"
             "});\n"
             "// CORRECT : retourne le typed client (possède la BaseAddress)\n"
             "services.AddScoped<IAnalysisEngine>(\n"
             "    sp => sp.GetRequiredService<MlWorkerAnalysisEngine>());"),
        sp(6),
        h2("5.2 Migrations EF Core"),
        info_table([
            ("InitialCreate",         "2026-08-12 — tables Users, Patients, Analyses"),
            ("AddSurgicalFields",     "2026-08-13 — 15 champs chirurgicaux CHU Nice"),
            ("AddModelVariant",       "2026-08-17 — colonne ModelVariant enum"),
            ("AddAnalysisErrorMessage","2026-08-28 — stockage message d'erreur ML"),
            ("AddPatientEmail",       "2026-08-28 — email pour notifications"),
            ("AddWarningsAndModelUsed","2026-08-30 — traçabilité fallback modèle"),
        ]),
        sp(6),
        h2("5.3 AnalysisProcessorService — Background Job"),
        p("Implémente BackgroundService (tâche de fond .NET) ET IAnalysisQueue (port de file)."),
        code("private readonly ConcurrentQueue<Guid> _queue = new();\n\n"
             "// Enqueue() appelé depuis le endpoint POST /analysis\n"
             "public void Enqueue(Guid id) => _queue.Enqueue(id);\n\n"
             "// Boucle de traitement : sondage toutes les 500 ms\n"
             "protected override async Task ExecuteAsync(CancellationToken ct)\n"
             "{\n"
             "    while (!ct.IsCancellationRequested)\n"
             "    {\n"
             "        if (_queue.TryDequeue(out var id))\n"
             "            _ = ProcessAsync(id, ct);   // fire-and-forget\n"
             "        await Task.Delay(500, ct);\n"
             "    }\n"
             "}"),
        p("Récupération au démarrage : les analyses Pending/Running sont re-enqueued."),
        sp(6),
        h2("5.4 Stockage des fichiers"),
        info_table([
            ("Uploads DICOM",    "/data/uploads/dicom/{patientId}/{guid}_{fileName}  (séries = répertoires)"),
            ("Sorties ML",       "/data/outputs/{patientId}/analyses/{analysisId}/  (monté en lecture seule dans l'API)"),
            ("Dataset corpus",   "/data/dataset/scan/{study}/{series}/*.dcm  (lecture seule, jamais écrit)"),
            ("Sécurité chemin",  "seriesRef : Path.GetFileName() uniquement, pas de traversée de répertoire"),
        ]),
        PageBreak(),
    ]
    return story

def build_api():
    story = [section_banner("6 · COUCHE API — ENDPOINTS & MIDDLEWARE"), sp(6)]
    story += [
        h2("6.1 Pile Middleware"),
        code("app.UseMiddleware<ErrorHandlingMiddleware>();   // catch → 500\n"
             "app.UseMiddleware<ResponseWrapperMiddleware>(); // enveloppe les erreurs\n"
             "app.UseSerilogRequestLogging();\n"
             "app.UseCors();            // origines dans appsettings\n"
             "app.UseAuthentication();  // JWT Keycloak\n"
             "app.UseAuthorization();"),
        sp(4),
        h2("6.2 Format de réponse uniforme"),
        code('{\n'
             '  "success": true,\n'
             '  "status": 200,\n'
             '  "message": "Patient créé avec succès",\n'
             '  "data": { "id": "...", "first_name": "Jean" },\n'
             '  "meta": { "total": 1, "skip": 0, "limit": 20 }\n'
             '}'),
        sp(4),
        h2("6.3 Tous les endpoints"),
        info_table([
            ("GET  /health",                        "Santé (BDD pinguée) — pas d'auth"),
            ("GET  /patients",                      "Liste paginée + recherche"),
            ("POST /patients",                      "Création — 201, validation FluentValidator"),
            ("PUT  /patients/{id}",                 "Mise à jour partielle"),
            ("DELETE /patients/{id}",               "Suppression"),
            ("POST /patients/{id}/dicom/upload",    "Upload série DICOM par lots — limit 128 MB"),
            ("POST /analysis",                      "Lance une analyse — 201 Pending"),
            ("GET  /analysis/{id}",                 "Statut + résultats"),
            ("GET  /analysis/patient/{pid}",        "Toutes les analyses d'un patient"),
            ("GET  /analysis/{id}/outputs",         "Artefacts ML (whitelist)"),
            ("GET  /analysis/{id}/outputs/{file}",  "Téléchargement artefact (gzip on-the-fly)"),
            ("POST /analysis/{id}/outputs/revision","Upload masque corrigé → worker re-mesure"),
            ("GET  /dataset/series",                "Liste les séries du corpus CHU Nice"),
            ("GET  /dataset/series/{id}/files",     "Index trié par Z anatomique"),
            ("GET  /dataset/files/{**path}",        "Coupe DICOM brute — auth obligatoire"),
            ("GET  /segment/status",                "Disponibilité MedSAM2 — toujours 200"),
            ("POST /segment/prompt",                "Segmentation interactive 1 coupe"),
            ("POST /segment/propagate",             "Propagation MedSAM2 en Z (max 32 coupes)"),
        ], col_widths=[6*cm, 11*cm]),
        sp(6),
        h2("6.4 Whitelist des sorties ML"),
        code("private static string? KindOf(string fileName) => fileName switch\n"
             "{\n"
             "    \"carotid_seg.dcm\"          => \"dicom_seg\",\n"
             "    \"mask_right.nii.gz\"  or\n"
             "    \"mask_left.nii.gz\"         => \"mask\",\n"
             "    \"diameter_profile.json\"    => \"profile\",\n"
             "    \"report.md\" or \"report.html\" => \"report\",\n"
             "    _ when PreviewName().IsMatch(fileName) => \"preview\",\n"
             "    _ when RevisionName().IsMatch(fileName) => \"revision\",\n"
             "    _ => null   // non servi\n"
             "};"),
        p("La même règle s'applique à la liste ET au téléchargement : un fichier absent de la "
          "liste ne se télécharge pas (pas de divergence possible)."),
        PageBreak(),
    ]
    return story

def build_ml():
    story = [section_banner("7 · WORKER ML PYTHON"), sp(6)]
    story += [
        h2("7.1 Architecture Python"),
        p("FastAPI + architecture hexagonale Python. Le worker est indépendant du backend : "
          "il communique uniquement par HTTP et volumes partagés."),
        info_table([
            ("Segmentation",    "TotalSegmentator 2.18 — modèle pré-entraîné, 150+ organes, GPU/CPU"),
            ("Mesure",          "TotalsegAdapter (stub actuel → valeurs fixes)"),
            ("Interactif",      "MedSAM2 — SAM2 adapté médical, prompté par points/boîtes"),
            ("Use Case",        "AnalyzeCarotid — charge DICOM, segmente, mesure, produit sorties"),
            ("Décision",        "domain/decision.py — NASCET ≥ 70% = chirurgie"),
            ("Calcul sténose",  "domain/stenosis.py — NASCET, ECST, gravité"),
        ]),
        sp(4),
        h2("7.2 Verrou mémoire (isolation pipeline)"),
        p("Un scanner = 7,65 Go de RAM. Conteneur = 8 Go. MedSAM2 = 2 Go. "
          "Le verrou empêche les exécutions simultanées :"),
        code("with heavy_work(\"analyse\",  wait=True ):  # attend si occupé\n"
             "    mesurer_les_deux_carotides()\n\n"
             "with heavy_work(\"prompt SAM\", wait=False):  # 409 si occupé\n"
             "    segmenter_une_coupe()"),
        sp(4),
        h2("7.3 Propagation MedSAM2"),
        p("L'utilisateur clique sur une coupe, le modèle propage le masque vers le haut ou le bas :"),
        b("direction = forward | backward (relatif à l'ordre de la série)"),
        b("slice_count ≤ 32 (limite mémoire : 8 Go / 32 coupes ≈ 250 Mo/coupe)"),
        b("Identifiant par SOPInstanceUID (pas par rang) — pas de décalage si les bords divergent"),
        b("Coupes non atteintes omises — ne réécrit pas les corrections du médecin"),
        sp(4),
        h2("7.4 Révision de masque"),
        code("POST /segment/revision\n"
             "  multipart: analysis_id, patient_id, dicom_path, model_variant, author, seg(.dcm)\n\n"
             "  → écrit /data/outputs/{patient}/{analysis}/carotid_seg.rev{N}.dcm\n"
             "  → écrit provenance JSON (auteur, date, mesures)\n"
             "  → re-mesure sur masque corrigé\n"
             "  → retourne MaskRevisionDto { revision, file, author, created_at, measurements }"),
        p("L'auteur vient du jeton JWT (jamais du corps) — trace immuable sur données de santé."),
        PageBreak(),
    ]
    return story

def build_frontend():
    story = [section_banner("8 · FRONTEND NEXT.JS"), sp(6)]
    story += [
        h2("8.1 Pages"),
        info_table([
            ("/",                    "Accueil — pipeline en 5 étapes, liens rapides"),
            ("/patients",            "Liste + recherche + pagination"),
            ("/patients/new",        "Formulaire création patient"),
            ("/patients/[id]",       "Dossier : démographie, uploads DICOM, historique analyses"),
            ("/analysis",            "Lancer une analyse, polling 2 s, affichage résultats + warnings"),
            ("/viewer",              "Viewer DICOM Cornerstone3D + segmentation MedSAM2"),
            ("/reports",             "Téléchargement des artefacts ML"),
        ]),
        sp(4),
        h2("8.2 services/api.ts"),
        p("Couche TypeScript typée vers le backend. Utilise NEXT_PUBLIC_API_URL "
          "(défaut http://localhost:8000). Toutes les fonctions retournent des types miroir des DTOs backend."),
        sp(4),
        h2("8.3 Viewer DICOM"),
        b("Cornerstone3D pour le rendu des coupes (axiale, sagittale, coronale)"),
        b("Slices triées par Z anatomique (ImagePositionPatient[2]), pas par nom de fichier"),
        b("Points envoyés en coordonnées image (pas écran) — zoom n'affecte pas les coordonnées"),
        b("Masques RLE décodés côté client : alternance fond/objet, début = fond"),
        PageBreak(),
    ]
    return story

def build_security():
    story = [section_banner("9 · SÉCURITÉ — KEYCLOAK, JWT, CORS"), sp(6)]
    story += [
        h2("9.1 Flux d'authentification"),
        code("1. Utilisateur → Keycloak : POST /token (login + password)\n"
             "2. Keycloak → Utilisateur : JWT (RS256, signé avec clé privée Keycloak)\n"
             "3. Utilisateur → Backend : GET /patients  Authorization: Bearer <jwt>\n"
             "4. Backend → Keycloak JWKS : valide la signature (clés publiques cachées)\n"
             "5. Backend extrait realm_access.roles → ClaimTypes.Role"),
        sp(4),
        h2("9.2 Configuration JWT (Program.cs)"),
        code("opts.Authority = config[\"Keycloak:Authority\"];\n"
             "opts.RequireHttpsMetadata = false;         // dev uniquement\n"
             "opts.TokenValidationParameters = new {\n"
             "    ValidateIssuer   = false,  // URL varie (interne/externe)\n"
             "    ValidateAudience = false,\n"
             "    ValidateLifetime = true,\n"
             "};"),
        sp(4),
        h2("9.3 CORS"),
        p("Origines autorisées dans appsettings.Development.json :"),
        code('"Cors": {\n'
             '  "AllowedOrigins": [\n'
             '    "http://localhost:3000", "http://localhost:3001", "http://localhost:3002",\n'
             '    "http://127.0.0.1:3000", "http://127.0.0.1:3001", "http://127.0.0.1:3002"\n'
             '  ]\n'
             '}'),
        p("Piège : sans launchSettings.json, dotnet run démarre en Production — "
          "appsettings.Development.json ignoré — CORS bloque tout. "
          "Solution : créer Properties/launchSettings.json avec ASPNETCORE_ENVIRONMENT=Development."),
        sp(4),
        h2("9.4 Sécurité des données de santé"),
        b("Données non anonymisées : nom, DDN, établissement dans les pixels DICOM"),
        b("Route /dataset/files/{path} authentifiée (corpus pas accessible sans token)"),
        b("Auteur révision masque : extrait du JWT, jamais du corps de la requête"),
        b("Provenance JSON immuable — trace de qui a corrigé quoi et quand"),
        b("Traversée de répertoire impossible : whitelist + Path.GetFileName() uniquement"),
        PageBreak(),
    ]
    return story

def build_dataflow():
    story = [section_banner("10 · FLUX DE DONNÉES COMPLET A→Z"), sp(6)]
    story += [
        h2("Scénario : lancer une analyse complète"),
        code("ÉTAPE 1 — Frontend : sélection patient + série DICOM\n"
             "  GET /patients → affiche la liste\n"
             "  GET /dataset/series → affiche les séries CHU Nice\n\n"
             "ÉTAPE 2 — Frontend : upload DICOM (si patient réel, pas corpus)\n"
             "  POST /patients/{id}/dicom/upload  (multipart, par lots de 20)\n"
             "  Retourne: dicom_path (répertoire)\n\n"
             "ÉTAPE 3 — Frontend : lancement analyse\n"
             "  POST /analysis  { patient_id, dicom_path, model_variant: \"base\" }\n"
             "  ← 201 Created { id, status: \"pending\" }\n\n"
             "ÉTAPE 4 — Backend : validation et mise en file\n"
             "  CreateAnalysisUseCase :\n"
             "    - patient existe ?\n"
             "    - dicom_path existe (File.Exists OR Directory.Exists) ?\n"
             "    - Analysis.Create() → statut Pending → persist\n"
             "  Endpoint : queue.Enqueue(analysis.Id)\n\n"
             "ÉTAPE 5 — AnalysisProcessorService (background)\n"
             "  TryDequeue() → analysis.MarkRunning() → persist\n"
             "  IAnalysisEngine.AnalyzeAsync() (timeout 10 min)\n\n"
             "ÉTAPE 6 — MlWorkerAnalysisEngine\n"
             "  POST http://ml:8001/analyze\n"
             "  { analysis_id, dicom_path, model_variant, patient_id }\n\n"
             "ÉTAPE 7 — Worker Python\n"
             "  AnalyzeCarotid : charge DICOM → TotalSegmentator → mesure → NASCET/ECST\n"
             "  Écrit /data/outputs/{patient}/{analysis}/ :\n"
             "    carotid_seg.dcm, mask_right/left.nii.gz, preview_*.png,\n"
             "    diameter_profile.json, report.md\n\n"
             "ÉTAPE 8 — Backend : persistance résultats\n"
             "  analysis.Complete(résultats) → statut Completed → persist\n"
             "  Email envoyé (best-effort)\n\n"
             "ÉTAPE 9 — Frontend : polling (toutes les 2 s)\n"
             "  GET /analysis/{id} → status != pending → stop polling\n"
             "  Affiche mesures, sévérité, recommandation, warnings\n\n"
             "ÉTAPE 10 — Frontend : consultation artefacts\n"
             "  GET /analysis/{id}/outputs → liste whitelist\n"
             "  GET /analysis/{id}/outputs/carotid_seg.dcm → gzip on-the-fly"),
        sp(6),
        h2("Gestion des erreurs"),
        info_table([
            ("Worker injoignable",       "HttpRequestException → Fail(\"connexion refusée\") → status=failed"),
            ("Mesure impossible",        "422 du worker → detail extrait → Fail(detail) → shown to user"),
            ("Modèle absent",            "fallback base → model_used ≠ model_requested → warning affiché"),
            ("Crash pendant Running",    "Recovery au démarrage : MarkPending() + re-enqueue"),
            ("DICOM path introuvable",   "CreateAnalysisUseCase vérifie ExistsAsync() avant création"),
        ]),
        PageBreak(),
    ]
    return story

def build_infra():
    story = [section_banner("11 · INFRASTRUCTURE DOCKER & DÉPLOIEMENT"), sp(6)]
    story += [
        h2("Services Docker Compose"),
        info_table([
            ("api",         ".NET 10 · port 8000 · attend postgres + keycloak (healthcheck)"),
            ("postgres",    "PostgreSQL 17 · port 5432 · volume postgres_data"),
            ("keycloak",    "Keycloak 24 · port 9090 · realm deepbridge importé au démarrage"),
            ("mailpit",     "SMTP dev · port 1025 (SMTP) + 8025 (UI) · capture emails"),
            ("pgadmin",     "Interface PgAdmin · port 5050"),
            ("ml",          "Python worker · profile ml · port 8001 · volumes dataset + outputs"),
        ]),
        sp(6),
        h2("Volumes"),
        info_table([
            ("postgres_data", "Données PostgreSQL — volume nommé, persistant"),
            ("dicom_uploads", "Fichiers DICOM uploadés — volume nommé"),
            ("/data/dataset", "Corpus CHU Nice — bind mount host, lecture seule dans tous"),
            ("/data/outputs", "Sorties ML — bind mount host, RW worker, RO api"),
            ("/data/models",  "Poids TotalSegmentator / MedSAM2 — bind mount host"),
        ]),
        sp(6),
        h2("launchSettings.json (développement)"),
        code('{\n'
             '  "profiles": {\n'
             '    "http": {\n'
             '      "commandName": "Project",\n'
             '      "applicationUrl": "http://localhost:8000",\n'
             '      "environmentVariables": {\n'
             '        "ASPNETCORE_ENVIRONMENT": "Development"\n'
             '      }\n'
             '    }\n'
             '  }\n'
             '}'),
        p("Sans ce fichier, dotnet run démarre en Production — appsettings.Development.json ignoré."),
        PageBreak(),
    ]
    return story

def build_concepts():
    story = [section_banner("12 · CONCEPTS TECHNIQUES CLÉS"), sp(6)]
    story += [
        h2("Glossaire médical"),
        info_table([
            ("DICOM",    "Digital Imaging and Communications in Medicine — standard images médicales"),
            ("NASCET",   "North American Symptomatic Carotid Endarterectomy Trial — référence distal"),
            ("ECST",     "European Carotid Surgery Trial — référence bulbe carotidien"),
            ("Sténose",  "Rétrécissement artériel. Carotidienne → risque d'AVC"),
            ("TSA",      "Troncs Supra-Aortiques — angioscanner carotidien"),
            ("nnU-Net",  "Framework de segmentation automatique (base de TotalSegmentator)"),
            ("MedSAM2",  "SAM2 adapté imagerie médicale — segmentation interactive (points/boîtes)"),
            ("RLE",      "Run-Length Encoding — compression masque binaire : counts alternants fond/objet"),
            ("SOPInstanceUID","Identifiant unique d'une coupe DICOM"),
        ]),
        sp(6),
        h2("Glossaire technique"),
        info_table([
            ("Port",           "Interface hexagonale — contrat sans implémentation"),
            ("Adapter",        "Implémentation concrète d'un port"),
            ("DTO",            "Data Transfer Object — schema API découplé du domaine"),
            ("Use Case",       "Classe applicative orchestrant une action métier"),
            ("Entity",         "Objet domaine avec identité (Patient, Analysis)"),
            ("Value Object",   "Objet immuable par valeur (StenosisResult)"),
            ("ConcurrentQueue","File thread-safe pour la file d'analyses"),
            ("BackgroundService","Service .NET tournant en fond, cycle de vie géré par le host"),
            ("Bearer Token",   "JWT dans l'entête Authorization: Bearer <token>"),
            ("JWKS",           "JSON Web Key Set — clés publiques Keycloak pour valider les JWT"),
            ("CORS",           "Cross-Origin Resource Sharing — politique d'accès inter-origines"),
            ("Gzip on-the-fly","Compression à la volée (DICOM SEG 34 Mo → 0,08 Mo, facteur 300)"),
        ]),
        PageBreak(),
    ]
    return story

def build_qa():
    story = [section_banner("13 · 50 QUESTIONS & RÉPONSES DE SOUTENANCE"), sp(6)]

    qa_list = [
        # Architecture
        ("Qu'est-ce que l'architecture hexagonale ? Pourquoi l'avoir choisie ?",
         "L'architecture hexagonale (Ports & Adapters) sépare la logique métier (domain + application) des "
         "détails d'infrastructure (BDD, HTTP, fichiers). On définit des interfaces (Ports) dans la couche "
         "application ; les implémentations concrètes (Adapters) vivent dans l'infrastructure. Avantages : "
         "testabilité (mock facile), réversibilité (swap PostgreSQL→MySQL = une ligne), lisibilité."),
        ("Quelle est la différence entre Domain, Application, Infrastructure et API ?",
         "Domain : entités pures (Patient, Analysis), value objects, enums — aucune dépendance externe. "
         "Application : use cases, interfaces (Ports), DTOs, validators — orchestre sans I/O direct. "
         "Infrastructure : implémentations concrètes (EF Core, HTTP clients, fichiers). "
         "API : endpoints Minimal API, middleware, auth JWT — point d'entrée HTTP."),
        ("Pourquoi avoir séparé IPatientQueryRepository et IPatientCommandRepository ?",
         "Principe de ségrégation d'interface (ISP). Un use case qui ne fait que lire n'a pas besoin "
         "d'un AddAsync. Cela permet de changer l'implémentation de la partie lecture sans toucher "
         "l'écriture, et rend les dépendances des classes plus claires."),
        ("Pourquoi utiliser des Use Cases plutôt que mettre la logique dans les endpoints ?",
         "Les Use Cases sont testables unitairement sans framework HTTP. L'endpoint devient une "
         "fine couche de mapping HTTP → domaine → HTTP. Toute la logique métier reste dans "
         "des classes réutilisables et sans état."),
        ("Qu'est-ce qu'un Value Object ? Donner un exemple dans ce projet.",
         "Un Value Object est immuable et défini par ses valeurs, pas par un identifiant. "
         "StenosisResult en est l'exemple : un record C# avec DStenosis, DDistal, DBulb, "
         "NascetPercent, EcstPercent, Severity. Deux StenosisResult avec les mêmes valeurs sont égaux."),
        # Sécurité
        ("Comment fonctionne l'authentification dans DeepBridge ?",
         "Keycloak gère l'identité. L'utilisateur s'authentifie auprès de Keycloak qui émet un JWT RS256. "
         "Le frontend inclut ce token dans Authorization: Bearer. Le backend valide la signature "
         "via le JWKS de Keycloak (clés publiques cachées). Les rôles sont extraits de realm_access.roles."),
        ("Pourquoi ValidateIssuer = false dans la config JWT ?",
         "L'URL de Keycloak varie entre l'URL interne Docker (keycloak:8080) et l'URL externe "
         "(localhost:9090). Les deux émettent des tokens valides mais avec des issuer différents. "
         "Désactiver ValidateIssuer évite un 401 selon l'origine de la requête."),
        ("Pourquoi la route /dataset/files est-elle authentifiée ?",
         "Le corpus CHU Nice n'est pas anonymisé — nom, date de naissance et établissement "
         "sont gravés dans les pixels DICOM. Rendre la route publique distribuerait des données "
         "de santé identifiables à quiconque connaît un chemin."),
        ("Comment l'auteur d'une révision de masque est-il garanti ?",
         "L'auteur est extrait du JWT (preferred_username ou identity.Name), jamais du corps de la "
         "requête. Un appelant ne peut pas se prétendre quelqu'un d'autre. La provenance est "
         "stockée dans un JSON immuable aux côtés du DICOM corrigé."),
        ("Qu'est-ce que CORS et pourquoi fallait-il le configurer ?",
         "Cross-Origin Resource Sharing : politique de sécurité navigateur qui bloque les requêtes "
         "d'une origine (localhost:3002) vers une autre (localhost:8000). Le backend doit "
         "explicitement autoriser l'origine frontend. Sans launchSettings.json, appsettings.Development.json "
         "était ignoré et seul localhost:3000 était autorisé."),
        # Analyse & ML
        ("Décrivez le flux complet d'une analyse, de la création à l'affichage des résultats.",
         "1) POST /analysis → CreateAnalysisUseCase crée une analyse Pending → enqueue. "
         "2) AnalysisProcessorService déqueue, marque Running, appelle MlWorkerAnalysisEngine. "
         "3) Backend POST /analyze au worker Python. "
         "4) Worker : charge DICOM, segmente (TotalSegmentator), mesure NASCET/ECST, écrit artefacts. "
         "5) Backend reçoit résultats → Complete() → persist. "
         "6) Frontend polling 2s → status Completed → affiche mesures + recommandation."),
        ("Que se passe-t-il si le worker ML est injoignable pendant une analyse ?",
         "HttpRequestException levée dans MlWorkerAnalysisEngine → attrapée dans ProcessAsync → "
         "analysis.Fail(message d'erreur) → statut Failed persité. Le frontend affichera le "
         "message d'erreur via error_message dans AnalysisDto. Un email est tenté (best-effort)."),
        ("Pourquoi n'utilise-t-on pas RabbitMQ ou Kafka pour la file d'analyses ?",
         "ConcurrentQueue en mémoire suffit pour un seul backend et une seule instance. La perte "
         "à l'arrêt est acceptable car l'état (Pending/Running) est en base — le recovery au "
         "démarrage rejoue les analyses interrompues. RabbitMQ est justifié uniquement pour "
         "la scalabilité multi-instances ou la durabilité garantie."),
        ("Comment fonctionne le recovery au démarrage ?",
         "RecoverPendingAnalysesAsync() récupère toutes les analyses en statut Pending ou Running. "
         "Les Running sont repassées en Pending (elles n'ont pas terminé avant le crash). "
         "Toutes sont re-enqueued pour traitement."),
        ("Que trackent ModelRequested, ModelUsed et Warnings ?",
         "ModelRequested = ce que l'utilisateur a demandé (ex: 'finetuned'). "
         "ModelUsed = ce que le worker a réellement utilisé (ex: 'base' si poids absents). "
         "Warnings = raisons du fallback. Permet d'afficher un avertissement clair au médecin."),
        # Mesure médicale
        ("Expliquez la formule NASCET.",
         "NASCET (%) = (D_distal − D_sténose) / D_distal × 100. "
         "D_sténose = diamètre au rétrécissement maximal. "
         "D_distal = diamètre sain en aval de la sténose (référence). "
         "Interprétation : 0% = artère saine, 100% = occlusion totale."),
        ("Quelle est la différence entre NASCET et ECST ?",
         "NASCET utilise D_distal comme référence (aval, artère saine). "
         "ECST utilise D_bulb comme référence (le bulbe carotidien, amont). "
         "Pour une même sténose, ECST donne un pourcentage plus élevé que NASCET. "
         "Les deux sont des références cliniques mondiales."),
        ("À partir de quel seuil NASCET recommande-t-on une chirurgie ?",
         "≥ 70% : chirurgie (endartériectomie) recommandée. "
         "50–69% : décision partagée médecin-patient. "
         "< 50% : surveillance médicale. Ces seuils viennent des études NASCET et ECST (1991–1998)."),
        ("Qu'est-ce que TotalSegmentator ?",
         "Modèle de segmentation 3D basé sur nnU-Net, pré-entraîné sur plus de 1 200 scans CT "
         "annotés. Il segmente 150+ organes dont les artères carotides. "
         "Utilisé dans DeepBridge pour identifier les masques carotidiens bilatéraux."),
        ("Qu'est-ce que MedSAM2 et à quoi sert-il dans ce projet ?",
         "MedSAM2 est SAM2 (Segment Anything Model 2) adapté à l'imagerie médicale. "
         "Il permet la segmentation interactive : le médecin clique sur une coupe (points positifs/négatifs "
         "ou boîte englobante), SAM2 génère un masque. La propagation étend le masque en Z "
         "pour couvrir plusieurs coupes sans re-cliquer."),
        # Code
        ("Pourquoi avoir utilisé les Minimal APIs plutôt que les Controllers ?",
         "Minimal APIs (ASP.NET Core 6+) : moins de boilerplate, endpoints définis en une ligne, "
         "logique colocalisée. Pour un projet de cette taille (< 20 endpoints), c'est plus lisible. "
         "Les Controllers sont préférables pour des APIs très grandes nécessitant des attributs "
         "centralisés (logging, validation, versioning)."),
        ("Comment fonctionne la validation des requêtes ?",
         "FluentValidation dans la couche application. Les validateurs "
         "(CreatePatientValidator, UpdatePatientValidator) définissent les règles. "
         "L'endpoint appelle validator.ValidateAsync(req) et retourne 422 UnprocessableEntity "
         "avec les erreurs détaillées si la validation échoue."),
        ("Quel est le rôle de ResponseWrapperMiddleware ?",
         "Intercepte les réponses d'erreur (4xx sans corps, 5xx) et les enveloppe dans "
         "ApiResponse<T> pour garantir un format JSON cohérent. "
         "Ne bufferise jamais les réponses 2xx (évite la corruption de gros fichiers DICOM)."),
        ("Pourquoi DisableAntiforgery() sur les routes de formulaire ?",
         "ASP.NET Core attache des métadonnées CSRF aux routes qui reçoivent IFormFile. "
         "L'application n'appelle pas UseAntiforgery(). Sans DisableAntiforgery(), "
         "la route retourne 500. La protection CSRF n'est pas nécessaire ici : "
         "l'auth passe par Bearer token, pas par cookie — aucun navigateur n'envoie le token automatiquement."),
        ("Comment sont sécurisées les sorties ML contre la traversée de répertoire ?",
         "La whitelist KindOf() filtre les noms de fichiers. Le download ne concatène aucun "
         "chemin fourni par l'appelant : il cherche dans la liste calculée depuis le disque "
         "(Artifacts()), puis sert uniquement si le nom demandé correspond à un artefact listé. "
         "Traversée de répertoire structurellement impossible."),
        # BDD
        ("Pourquoi RiskFactors est stocké en JSON et non en text[] PostgreSQL ?",
         "Portabilité : text[] est spécifique à PostgreSQL. JSON fonctionne aussi sur SQLite "
         "(tests) et MySQL. De plus, le contenu est un tableau libre (pas d'enum fini) "
         "dont la taille varie par patient — JSON est naturel ici."),
        ("Comment les migrations EF Core sont-elles gérées ?",
         "Code-first : les entités définissent le schéma. "
         "dotnet ef migrations add NomMigration génère le fichier. "
         "db.Database.MigrateAsync() au démarrage applique les migrations en attente. "
         "En production, un job d'initialisation dédié devrait le faire pour éviter les race conditions."),
        ("Pourquoi les entités n'ont-elles pas de propriétés de navigation EF Core ?",
         "DDD pur : les agrégats sont indépendants. Pas de Patient.Analyses navigation — "
         "on charge séparément via AnalysisRepository. Évite le lazy loading accidentel "
         "(N+1 queries) et les cycles de sérialisation JSON."),
        # Fichiers & stockage
        ("Comment les uploads DICOM sont-ils sécurisés ?",
         "1) Extension validée (.dcm, .zip, .tar, .gz). "
         "2) Taille limitée à 128 MB par Kestrel. "
         "3) seriesRef traité avec Path.GetFileName() uniquement — pas de traversée de répertoire. "
         "4) Stockage dans /data/uploads/{patientId}/{guid}_{filename} — UUID évite les collisions."),
        ("Pourquoi /data/outputs est monté en lecture seule dans l'API ?",
         "Les droits encodent la propriété : le worker produit les masques, l'API les sert. "
         "Monter en RO dans l'API rend architecturalement impossible toute écriture accidentelle. "
         "Une révision passe par le worker (via relay) — pas par l'API directement."),
        ("Expliquez la compression gzip on-the-fly pour le DICOM SEG.",
         "Le fichier carotid_seg.dcm pèse ~34 Mo. Gzippé : ~0,08 Mo (facteur ≈ 300). "
         "Si le client envoie Accept-Encoding: gzip, l'API compresse en mémoire avant envoi. "
         "Les .nii.gz et .png ne sont pas recompressés (déjà compressés — un second passage alourdirait)."),
        # Dataset
        ("D'où vient le dataset CHU Nice ?",
         "Centre Hospitalier Universitaire de Nice, 2020–2021. 150 études d'angioscanner "
         "carotidien (TSA), format DICOM compressé en archives .cab dans un ZIP. "
         "651 dossiers chirurgicaux associés dans un fichier Excel (BaseCarotideAnonymisee.xlsx)."),
        ("Comment le manifest.csv est-il généré ?",
         "ml/tools/inventory.py lit le fichier ZIP d'archives .cab, extrait les métadonnées DICOM "
         "(SeriesDescription, SeriesInstanceUID, ImagePositionPatient) sans décompresser les images. "
         "Il filtre les séries TSA (contiennent 'TSA' dans SeriesDescription) et écrit manifest.csv. "
         "Ensuite extract_studies.py extrait les DICOM vers scan/{study}/{series}/*.dcm."),
        ("Pourquoi ManifestDatasetCatalog trie les coupes par Z et non par nom de fichier ?",
         "Les noms DICOM sont souvent '1.dcm', '2.dcm', '10.dcm', '100.dcm'. "
         "En ordre lexicographique : 1, 10, 100, 2 — ordre anatomique faux. "
         "ImagePositionPatient[2] (coordonnée Z en mm) donne l'ordre physiologique réel."),
        # Frontend
        ("Comment le frontend poll-t-il l'état d'une analyse ?",
         "Polling toutes les 2 secondes : GET /analysis/{id}. "
         "Arrêt quand status != 'pending' et != 'running'. "
         "Pas de WebSocket — le polling suffit pour une opération de plusieurs minutes."),
        ("Pourquoi les points MedSAM2 sont-ils en coordonnées image et non écran ?",
         "Le zoom côté navigateur ne doit pas changer le pixel ciblé dans le DICOM. "
         "Cornerstone3D fournit les coordonnées dans l'espace image. "
         "Envoyer les coordonnées écran obligerait le worker à connaître le zoom client."),
        # Docker / Infra
        ("Pourquoi l'API attend-elle que Keycloak soit healthy avant de démarrer ?",
         "Le backend télécharge le JWKS de Keycloak au démarrage pour valider les tokens. "
         "Si Keycloak n'est pas prêt, le téléchargement échoue et l'authentification est cassée. "
         "La condition service_healthy dans docker-compose attend la probe /health de Keycloak."),
        ("Comment le projet peut-il être lancé en production ?",
         "1) docker-compose up -d (services de base). "
         "2) docker-compose --profile ml up -d (avec le worker ML). "
         "3) Variables d'env dans .env (gitignored). "
         "4) Volumes montés depuis le host pour le corpus et les modèles. "
         "En prod réelle : reverse proxy TLS (Caddy/Nginx), S3 pour les uploads, RabbitMQ pour la file."),
        ("Qu'est-ce que Mailpit et pourquoi l'utiliser ?",
         "Serveur SMTP factice pour le développement. Capture tous les emails sans les envoyer. "
         "UI accessible sur localhost:8025. Permet de tester les notifications d'analyse "
         "(succès, échec) sans configurer un vrai SMTP."),
        # Questions ouvertes / conception
        ("Quelle est la principale limitation actuelle du système ?",
         "La mesure des diamètres est un stub (valeurs fixes). TotalSegmentator segmente correctement "
         "mais l'extraction des diamètres réels à partir du masque 3D n'est pas encore implémentée. "
         "Le NASCET/ECST calculé est donc fictif pour l'instant."),
        ("Comment passeriez-vous en production multi-instances ?",
         "1) Remplacer ConcurrentQueue par RabbitMQ (changer DependencyInjection.cs uniquement). "
         "2) Remplacer LocalFileStorageService par S3Adapter. "
         "3) Ajouter load balancer devant l'API. "
         "4) Sticky sessions Keycloak ou partage de secrets. "
         "L'architecture hexagonale rend ces changements localisés et non-intrusifs."),
        ("Pourquoi ne pas stocker les tokens Keycloak en base de données ?",
         "Les tokens JWT sont auto-porteurs : leur validité est vérifiable sans état serveur "
         "(via JWKS). Les stocker en base serait redondant et poserait des problèmes de "
         "révocation. La révocation se fait côté Keycloak (blacklist session)."),
        ("Comment fonctionne le verrou mémoire du worker Python ?",
         "heavy_work() est un context manager threading.Lock. "
         "wait=True : attend (analyses) ; wait=False : lève une exception → 409 (prompts interactifs). "
         "Le lock empêche deux pipelines TotalSegmentator simultanés qui dépasseraient 8 Go de RAM."),
        ("Que se passe-t-il si l'analyse se plante à mi-chemin dans le worker ?",
         "Le worker retourne un 5xx. MlWorkerAnalysisEngine lève InvalidOperationException. "
         "ProcessAsync l'attrape → analysis.Fail(message). Les artefacts partiellement écrits "
         "restent sur le disque mais ne sont pas servis (analyse en statut Failed → no outputs route called)."),
        ("Pourquoi avoir un seul endpoint POST /segment/propagate plutôt que plein de POST /segment/prompt ?",
         "La propagation utilise le video predictor de SAM2 qui garde un état mémoire entre les coupes. "
         "Envoyer N prompts indépendants perdrait cet état et donnerait des masques incohérents. "
         "Un seul appel propagate traite toutes les coupes en séquence avec la mémoire partagée."),
        ("Expliquez la différence entre slice_count et le nombre de coupes retournées par propagate.",
         "slice_count est le maximum demandé. Le worker peut retourner moins si : "
         "1) la série se termine avant (bord du volume). "
         "2) le masque disparaît (modèle ne détecte plus la structure). "
         "Les coupes non atteintes sont omises de la réponse (pas de masque vide envoyé)."),
        ("Pourquoi les révisions de masque n'écrasent-elles pas carotid_seg.dcm ?",
         "carotid_seg.dcm est la baseline de la machine. Les révisions .rev1.dcm, .rev2.dcm "
         "permettent de comparer la correction humaine à l'original et entre révisions successives. "
         "Écraser l'original détruirait la baseline d'évaluation."),
        ("Comment seriez-vous amélioré ce projet avec plus de temps ?",
         "1) Implémentation réelle de la mesure de diamètre (centerline + rayon depuis masque 3D). "
         "2) Entraînement modèle FineTuned sur CHU Nice. "
         "3) 3D viewer Cornerstone pour visualiser le masque en volume. "
         "4) Tests unitaires et d'intégration plus complets. "
         "5) CI/CD GitHub Actions avec déploiement automatique sur VPS."),
        ("Quelle est votre contribution personnelle au projet (backend) ?",
         "Architecture hexagonale complète : entités, use cases, ports. "
         "Tous les endpoints Minimal API. Intégration Keycloak JWT. "
         "AnalysisProcessorService (file + recovery). "
         "Routes dataset (manifest catalog, series index, fichiers DICOM). "
         "Routes révision masque (relay ML + whitelist). "
         "MlWorkerSegmentationPrompter (POST /segment/prompt et propagate). "
         "CORS multi-port, launchSettings.json. Migrations EF Core."),
        ("Quel est le rôle d'Entity Framework Core dans ce projet ?",
         "ORM code-first : les classes C# définissent le schéma. "
         "EF Core génère les migrations SQL et les applique au démarrage. "
         "Les repositories utilisent DbContext pour les requêtes LINQ. "
         "Les configurations fluentes (Configurations/) mappent les propriétés (JSON, enums, colonnes)."),
        ("Pourquoi utiliser des GUIDs plutôt que des integers pour les IDs ?",
         "GUIDs : générables sans base de données (factory sans round-trip), non prédictibles "
         "(sécurité : impossible d'énumérer /patients/1, /patients/2), "
         "globalement uniques (pratiques si fusion de bases). "
         "Inconvénients : index BTree moins performant, lisibilité moindre."),
    ]

    for i, (question, reponse) in enumerate(qa_list, 1):
        story.append(KeepTogether([
            q(i, question),
            a(reponse),
        ]))

    story.append(PageBreak())
    return story

def build_conclusion():
    story = [section_banner("CONCLUSION"), sp(8)]
    story += [
        p("DeepBridge est un projet full-stack de niveau professionnel couvrant : architecture "
          "logicielle avancée (hexagonale, DDD), intégration d'IA médicale (TotalSegmentator, MedSAM2), "
          "sécurité (Keycloak, JWT, CORS), gestion asynchrone (BackgroundService, ConcurrentQueue), "
          "et déploiement conteneurisé (Docker Compose)."),
        sp(6),
        p("Points forts à mettre en avant lors de la soutenance :"),
        b("Architecture hexagonale rigoureuse — chaque couche testable et remplaçable"),
        b("Sécurité des données de santé — authentification JWT, routes protégées, provenance"),
        b("Pipeline ML complet — segmentation → mesure → calcul NASCET/ECST → rapport"),
        b("Traçabilité des décisions — model_requested vs model_used, warnings explicites"),
        b("Résilience — recovery au démarrage, gestion des erreurs ML, timeout contrôlé"),
        sp(8),
        Paragraph("Bonne soutenance — vous avez le niveau pour décrocher 100/100 ! 🎯",
                  ParagraphStyle("Final", fontName="Helvetica-Bold", fontSize=13,
                                 textColor=VERT, alignment=TA_CENTER, spaceBefore=10)),
    ]
    return story

# ── Assemblage du document ────────────────────────────────────────────────────

def build_document():
    doc = SimpleDocTemplate(
        OUTPUT,
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm,
        title="DeepBridge — Guide de Soutenance",
        author="Carlory",
    )

    story = []
    story += build_cover()
    story += build_toc()
    story += build_overview()
    story += build_architecture()
    story += build_domain()
    story += build_application()
    story += build_infrastructure()
    story += build_api()
    story += build_ml()
    story += build_frontend()
    story += build_security()
    story += build_dataflow()
    story += build_infra()
    story += build_concepts()
    story += build_qa()
    story += build_conclusion()

    doc.build(story)
    print(f"PDF généré : {OUTPUT}")
    print(f"Taille : {os.path.getsize(OUTPUT) / 1024:.0f} Ko")

if __name__ == "__main__":
    build_document()
