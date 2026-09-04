using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations;

public partial class IncreaseRecommendationLength : Migration
{
    protected override void Up(MigrationBuilder migrationBuilder)
    {
        // varchar(100) se franchissait silencieusement pour les recommandations LLM longues
        // et déclenchait une DbUpdateException qui faisait passer l'analyse en Failed.
        migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN recommendation TYPE character varying(500);");
        migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN recommendation_rationale TYPE character varying(2000);");
    }

    protected override void Down(MigrationBuilder migrationBuilder)
    {
        migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN recommendation TYPE character varying(100);");
        migrationBuilder.Sql("ALTER TABLE analyses ALTER COLUMN recommendation_rationale TYPE character varying(1000);");
    }
}
