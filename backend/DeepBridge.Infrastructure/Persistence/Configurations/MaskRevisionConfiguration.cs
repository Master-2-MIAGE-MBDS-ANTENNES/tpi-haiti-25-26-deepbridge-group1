using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;

namespace DeepBridge.Infrastructure.Persistence.Configurations;

public class MaskRevisionConfiguration : IEntityTypeConfiguration<MaskRevision>
{
    public void Configure(EntityTypeBuilder<MaskRevision> builder)
    {
        builder.ToTable("mask_revisions");
        builder.HasKey(r => r.Id);
        builder.Property(r => r.Id).HasColumnName("id");
        builder.Property(r => r.AnalysisId).HasColumnName("analysis_id");
        builder.Property(r => r.RevisionNumber).HasColumnName("revision_number");
        builder.Property(r => r.FileName).HasColumnName("file_name").HasMaxLength(200);
        builder.Property(r => r.Author).HasColumnName("author").HasMaxLength(200);
        builder.Property(r => r.CreatedAt).HasColumnName("created_at");
        builder.Property(r => r.MeasurementsJson).HasColumnName("measurements_json");

        builder.HasIndex(r => r.AnalysisId).HasDatabaseName("ix_mask_revisions_analysis_id");
        builder.HasOne<Analysis>().WithMany().HasForeignKey(r => r.AnalysisId).OnDelete(DeleteBehavior.Cascade);
    }
}
