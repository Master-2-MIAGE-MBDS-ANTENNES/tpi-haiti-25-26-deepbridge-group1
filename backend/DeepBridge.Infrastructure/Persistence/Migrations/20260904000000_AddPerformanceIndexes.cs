using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddPerformanceIndexes : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateIndex(
                name: "ix_analyses_status",
                table: "analyses",
                column: "status");

            migrationBuilder.CreateIndex(
                name: "ix_analyses_patient_id_created_at",
                table: "analyses",
                columns: ["patient_id", "created_at"],
                descending: [false, true]);

            migrationBuilder.CreateIndex(
                name: "ix_patients_deleted_at",
                table: "patients",
                column: "deleted_at");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropIndex(
                name: "ix_analyses_status",
                table: "analyses");

            migrationBuilder.DropIndex(
                name: "ix_analyses_patient_id_created_at",
                table: "analyses");

            migrationBuilder.DropIndex(
                name: "ix_patients_deleted_at",
                table: "patients");
        }
    }
}
