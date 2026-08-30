using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class NormalizeAnalysisWarnings : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            // La migration précédente a créé `warnings` avec un défaut de chaîne VIDE, qui
            // n'est pas du JSON valide : les 369 analyses antérieures devenaient illisibles
            // et GET /analysis/{id} rendait 500. On normalise les lignes existantes et on
            // corrige le défaut pour toute insertion faite hors EF.
            migrationBuilder.Sql("UPDATE analyses SET warnings = '[]' WHERE warnings IS NULL OR warnings = '';");
            migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN warnings SET DEFAULT '[]';");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN warnings SET DEFAULT '';");
        }
    }
}
