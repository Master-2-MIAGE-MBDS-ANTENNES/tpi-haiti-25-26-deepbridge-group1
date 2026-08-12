using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using Microsoft.EntityFrameworkCore;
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
        builder.Property(a => a.DicomPath).HasColumnName("dicom_path").HasMaxLength(500);
        builder.Property(a => a.SuccessProbability).HasColumnName("success_probability");
        builder.Property(a => a.ComplicationRisk).HasColumnName("complication_risk");
        builder.Property(a => a.Recommendation).HasColumnName("recommendation").HasMaxLength(100);
        builder.Property(a => a.RecommendationRationale).HasColumnName("recommendation_rationale").HasMaxLength(1000);
        builder.Property(a => a.LlmReport).HasColumnName("llm_report");
        builder.Property(a => a.CreatedAt).HasColumnName("created_at");
        builder.Property(a => a.CompletedAt).HasColumnName("completed_at");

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
    }
}
