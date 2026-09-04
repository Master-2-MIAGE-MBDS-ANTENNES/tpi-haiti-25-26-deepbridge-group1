using Microsoft.EntityFrameworkCore.Migrations;
#nullable disable
namespace DeepBridge.Infrastructure.Persistence.Migrations;

public partial class FixMrnPartialUniqueIndex : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        // Remplace l'index unique global par un index partiel : deux patients peuvent avoir
        // le même MRN si l'un est soft-supprimé. Sans ça, EF dit "MRN libre" (HasQueryFilter
        // exclut les supprimés) mais PostgreSQL rejette l'INSERT avec une violation de contrainte.
        migrationBuilder.Sql("DROP INDEX IF EXISTS \"IX_patients_medical_record_number\";");
        migrationBuilder.Sql(@"CREATE UNIQUE INDEX uq_patients_mrn_active
            ON patients (medical_record_number)
            WHERE deleted_at IS NULL;");
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.Sql("DROP INDEX IF EXISTS uq_patients_mrn_active;");
        migrationBuilder.Sql("CREATE UNIQUE INDEX \"IX_patients_medical_record_number\" ON patients (medical_record_number);");
    }
}
