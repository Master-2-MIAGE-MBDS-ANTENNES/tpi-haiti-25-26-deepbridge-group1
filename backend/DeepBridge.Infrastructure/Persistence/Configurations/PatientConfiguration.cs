using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Metadata.Builders;
using System.Text.Json;

namespace DeepBridge.Infrastructure.Persistence.Configurations;

public class PatientConfiguration : IEntityTypeConfiguration<Patient>
{
    public void Configure(EntityTypeBuilder<Patient> builder)
    {
        builder.ToTable("patients");
        builder.HasKey(p => p.Id);
        builder.Property(p => p.Id).HasColumnName("id");
        builder.Property(p => p.FirstName).HasColumnName("first_name").IsRequired().HasMaxLength(100);
        builder.Property(p => p.LastName).HasColumnName("last_name").IsRequired().HasMaxLength(100);
        builder.Property(p => p.DateOfBirth).HasColumnName("date_of_birth");
        builder.Property(p => p.Sex).HasColumnName("sex").HasMaxLength(10);
        builder.Property(p => p.MedicalRecordNumber).HasColumnName("medical_record_number").IsRequired().HasMaxLength(50);
        builder.HasIndex(p => p.MedicalRecordNumber)
               .IsUnique()
               .HasFilter("deleted_at IS NULL")
               .HasDatabaseName("uq_patients_mrn_active");
        builder.Property(p => p.Symptomatic).HasColumnName("symptomatic");
        builder.Property(p => p.RiskFactors).HasColumnName("risk_factors")
            .HasConversion(
                v => JsonSerializer.Serialize(v, (JsonSerializerOptions?)null),
                // Même garde que sur Analysis.Warnings : une chaîne vide fait lever
                // Deserialize. Le défaut n'a jamais été déclenché ici, il n'attendait qu'une
                // ligne écrite hors EF.
                v => string.IsNullOrWhiteSpace(v)
                    ? new List<string>()
                    : JsonSerializer.Deserialize<List<string>>(v, (JsonSerializerOptions?)null) ?? new List<string>());
        builder.Property(p => p.Notes).HasColumnName("notes").HasMaxLength(2000);
        builder.Property(p => p.Email).HasColumnName("email").HasMaxLength(254);
        builder.Property(p => p.CreatedBy).HasColumnName("created_by");
        builder.Property(p => p.CreatedAt).HasColumnName("created_at");
        builder.Property(p => p.UpdatedAt).HasColumnName("updated_at");
        builder.Property(p => p.DeletedAt).HasColumnName("deleted_at");
        builder.HasQueryFilter(p => p.DeletedAt == null);
        builder.HasIndex(p => p.DeletedAt).HasDatabaseName("ix_patients_deleted_at");
    }
}
