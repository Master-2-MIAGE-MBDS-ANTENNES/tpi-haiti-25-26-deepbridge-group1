using System.Text.Json;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.ChangeTracking;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

namespace DeepBridge.Infrastructure.Persistence.Configurations;

public class AnalysisConfiguration : IEntityTypeConfiguration<Analysis>
{
    public void Configure(EntityTypeBuilder<Analysis> builder)
    {
        builder.ToTable("analyses");
        builder.HasKey(a => a.Id);
        builder.Property(a => a.Id).HasColumnName("id");
        builder.Property(a => a.PatientId).HasColumnName("patient_id");
        builder.Property(a => a.Status).HasColumnName("status")
            .HasConversion(s => s.ToString().ToLowerInvariant(), s => Enum.Parse<AnalysisStatus>(s, true));

        builder.Property(a => a.ModelVariant).HasColumnName("model_variant").HasMaxLength(20)
            .HasConversion(v => v.ToString().ToLowerInvariant(), v => Enum.Parse<ModelVariant>(v, true));
        builder.Property(a => a.DicomPath).HasColumnName("dicom_path").HasMaxLength(500);
        builder.Property(a => a.SuccessProbability).HasColumnName("success_probability");
        builder.Property(a => a.ComplicationRisk).HasColumnName("complication_risk");
        builder.Property(a => a.Recommendation).HasColumnName("recommendation").HasMaxLength(500);
        builder.Property(a => a.RecommendationRationale).HasColumnName("recommendation_rationale").HasMaxLength(2000);
        builder.Property(a => a.LlmReport).HasColumnName("llm_report");
        builder.Property(a => a.ErrorMessage).HasColumnName("error_message");
        builder.Property(a => a.ModelRequested).HasColumnName("model_requested").HasMaxLength(20);
        builder.Property(a => a.ModelUsed).HasColumnName("model_used").HasMaxLength(20);
        // Même conversion que Patient.RiskFactors : une liste courte, lue en bloc, jamais
        // filtrée en SQL — une table dédiée coûterait une jointure pour rien.
        builder.Property(a => a.Warnings).HasColumnName("warnings")
            .HasConversion(
                v => JsonSerializer.Serialize(v, (JsonSerializerOptions?)null),
                // Une chaîne vide N'EST PAS du JSON : Deserialize lève dessus. Les lignes
                // antérieures à la migration valent '' (défaut de la colonne ajoutée), donc
                // sans cette garde toute lecture d'une analyse ancienne part en 500 — y
                // compris GET /analysis/{id} et /analysis/patient/{id}.
                v => string.IsNullOrWhiteSpace(v)
                    ? new List<string>()
                    : JsonSerializer.Deserialize<List<string>>(v, (JsonSerializerOptions?)null) ?? new List<string>(),
                // Sans comparateur, EF compare les RÉFÉRENCES : une liste modifiée en place
                // ne serait jamais détectée comme sale et ne partirait pas en base. Ici la
                // liste est toujours remplacée en bloc par Complete(), donc le défaut serait
                // sans effet — mais il coûte trois lignes de le fermer.
                new ValueComparer<List<string>>(
                    (a, b) => a != null && b != null && a.SequenceEqual(b),
                    v => v.Aggregate(0, (h, s) => HashCode.Combine(h, s.GetHashCode())),
                    v => v.ToList()));
        builder.Property(a => a.CreatedAt).HasColumnName("created_at");
        builder.Property(a => a.CompletedAt).HasColumnName("completed_at");
        builder.Property(a => a.DeletedAt).HasColumnName("deleted_at");
        builder.HasQueryFilter(a => a.DeletedAt == null);

        // Surgical record columns
        builder.Property(a => a.InterventionDate).HasColumnName("intervention_date");
        builder.Property(a => a.SurgicalTechnique).HasColumnName("surgical_technique");
        builder.Property(a => a.ShuntUsed).HasColumnName("shunt_used");
        builder.Property(a => a.Arteriography).HasColumnName("arteriography");
        builder.Property(a => a.ReIntervention).HasColumnName("re_intervention");
        builder.Property(a => a.Anomaly).HasColumnName("anomaly");
        builder.Property(a => a.AnomalyNote).HasColumnName("anomaly_note").HasMaxLength(500);
        builder.Property(a => a.NeurologicalComplication).HasColumnName("neurological_complication");
        builder.Property(a => a.AitAvc).HasColumnName("ait_avc");
        builder.Property(a => a.CardiacComplication).HasColumnName("cardiac_complication");
        builder.Property(a => a.ComplicationAt30Days).HasColumnName("complication_at_30_days");
        builder.Property(a => a.SurgeryStartTime).HasColumnName("surgery_start_time");
        builder.Property(a => a.SurgeryEndTime).HasColumnName("surgery_end_time");
        builder.Property(a => a.ClampingDurationMinutes).HasColumnName("clamping_duration_minutes");
        builder.Property(a => a.Hematoma).HasColumnName("hematoma");
        builder.Property(a => a.ProcedureCodes).HasColumnName("procedure_codes").HasMaxLength(500);
        builder.Property(a => a.SurgeryComments).HasColumnName("surgery_comments").HasMaxLength(2000);

        builder.OwnsOne(a => a.RightCarotid, rc =>
        {
            rc.Property(r => r.DStenosis).HasColumnName("right_d_stenosis");
            rc.Property(r => r.DDistal).HasColumnName("right_d_distal");
            rc.Property(r => r.DBulb).HasColumnName("right_d_bulb");
            rc.Property(r => r.NascetPercent).HasColumnName("right_nascet_percent");
            rc.Property(r => r.EcstPercent).HasColumnName("right_ecst_percent");
            rc.Property(r => r.Severity).HasColumnName("right_severity").HasMaxLength(20);
        });

        builder.OwnsOne(a => a.LeftCarotid, lc =>
        {
            lc.Property(r => r.DStenosis).HasColumnName("left_d_stenosis");
            lc.Property(r => r.DDistal).HasColumnName("left_d_distal");
            lc.Property(r => r.DBulb).HasColumnName("left_d_bulb");
            lc.Property(r => r.NascetPercent).HasColumnName("left_nascet_percent");
            lc.Property(r => r.EcstPercent).HasColumnName("left_ecst_percent");
            lc.Property(r => r.Severity).HasColumnName("left_severity").HasMaxLength(20);
        });

        builder.HasOne<Patient>().WithMany().HasForeignKey(a => a.PatientId).OnDelete(DeleteBehavior.Cascade);

        builder.HasIndex(a => a.Status).HasDatabaseName("ix_analyses_status");
        builder.HasIndex(a => new { a.PatientId, a.CreatedAt })
               .IsDescending(false, true)
               .HasDatabaseName("ix_analyses_patient_id_created_at");
    }
}
