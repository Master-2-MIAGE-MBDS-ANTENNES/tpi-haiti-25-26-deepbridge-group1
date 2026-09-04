using Microsoft.EntityFrameworkCore.Migrations;
#nullable disable
namespace DeepBridge.Infrastructure.Persistence.Migrations;

public partial class AddAnalysesDeletedAtIndex : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.Sql("CREATE INDEX IF NOT EXISTS ix_analyses_deleted_at ON analyses (deleted_at);");
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.Sql("DROP INDEX IF EXISTS ix_analyses_deleted_at;");
    }
}
