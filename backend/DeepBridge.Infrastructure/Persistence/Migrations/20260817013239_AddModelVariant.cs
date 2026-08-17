using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddModelVariant : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            // defaultValue "base" et non "" : les lignes existantes sont relues via
            // Enum.Parse<ModelVariant>, qui échouerait sur une chaîne vide.
            migrationBuilder.AddColumn<string>(
                name: "model_variant",
                table: "analyses",
                type: "character varying(20)",
                maxLength: 20,
                nullable: false,
                defaultValue: "base");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropColumn(
                name: "model_variant",
                table: "analyses");
        }
    }
}
