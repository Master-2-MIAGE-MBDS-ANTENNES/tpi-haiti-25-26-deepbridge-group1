using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations;

public partial class AddPatientSearchTrigram : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        // pg_trgm permet l'indexation GIN des requêtes ILIKE '%search%' — sans cette
        // extension, un LIKE avec wildcard de tête ne peut pas utiliser d'index B-tree
        // et force un seq scan sur l'ensemble de la table patients.
        // ix_analyses_deleted_at soutient le HasQueryFilter(a => a.DeletedAt == null) sur
        // toutes les requêtes d'analyses — sans lui, chaque SELECT fait un seq scan.
        migrationBuilder.Sql("CREATE INDEX IF NOT EXISTS ix_analyses_deleted_at ON analyses (deleted_at);");

        migrationBuilder.Sql("CREATE EXTENSION IF NOT EXISTS pg_trgm;");

        // Index GIN trigramme sur la concaténation des colonnes de recherche. Un seul
        // index composite évite d'en maintenir trois et permet au planner de l'utiliser
        // quelle que soit la colonne qui correspond.
        migrationBuilder.Sql("""
            CREATE INDEX IF NOT EXISTS ix_patients_search_trgm
                ON patients
                USING gin ((
                    lower(coalesce(first_name, '')) || ' ' ||
                    lower(coalesce(last_name, ''))  || ' ' ||
                    lower(coalesce(medical_record_number, ''))
                ) gin_trgm_ops)
                WHERE deleted_at IS NULL;
            """);
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.Sql("DROP INDEX IF EXISTS ix_patients_search_trgm;");
        migrationBuilder.Sql("DROP INDEX IF EXISTS ix_analyses_deleted_at;");
    }
}
