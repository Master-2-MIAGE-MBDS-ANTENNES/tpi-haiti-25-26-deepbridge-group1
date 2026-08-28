using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddPatientEmail : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<string>(
                name: "email",
                table: "patients",
                type: "character varying(254)",
                maxLength: 254,
                nullable: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropColumn(
                name: "email",
                table: "patients");
        }
    }
}
