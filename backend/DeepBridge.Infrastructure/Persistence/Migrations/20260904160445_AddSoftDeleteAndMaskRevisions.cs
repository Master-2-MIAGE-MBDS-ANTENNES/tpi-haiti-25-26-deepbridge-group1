using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddSoftDeleteAndMaskRevisions : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropIndex(
                name: "IX_analyses_patient_id",
                table: "analyses");

            migrationBuilder.AddColumn<string>(
                name: "created_by",
                table: "patients",
                type: "text",
                nullable: true);

            migrationBuilder.AddColumn<DateTime>(
                name: "deleted_at",
                table: "patients",
                type: "timestamp with time zone",
                nullable: true);

            migrationBuilder.AddColumn<DateTime>(
                name: "deleted_at",
                table: "analyses",
                type: "timestamp with time zone",
                nullable: true);

            migrationBuilder.CreateTable(
                name: "mask_revisions",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    analysis_id = table.Column<Guid>(type: "uuid", nullable: false),
                    revision_number = table.Column<int>(type: "integer", nullable: false),
                    file_name = table.Column<string>(type: "character varying(200)", maxLength: 200, nullable: false),
                    author = table.Column<string>(type: "character varying(200)", maxLength: 200, nullable: false),
                    created_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: false),
                    measurements_json = table.Column<string>(type: "text", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_mask_revisions", x => x.id);
                    table.ForeignKey(
                        name: "FK_mask_revisions_analyses_analysis_id",
                        column: x => x.analysis_id,
                        principalTable: "analyses",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateIndex(
                name: "ix_patients_deleted_at",
                table: "patients",
                column: "deleted_at");

            migrationBuilder.CreateIndex(
                name: "ix_analyses_patient_id_created_at",
                table: "analyses",
                columns: new[] { "patient_id", "created_at" },
                descending: new[] { false, true });

            migrationBuilder.CreateIndex(
                name: "ix_analyses_status",
                table: "analyses",
                column: "status");

            migrationBuilder.CreateIndex(
                name: "ix_mask_revisions_analysis_id",
                table: "mask_revisions",
                column: "analysis_id");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "mask_revisions");

            migrationBuilder.DropIndex(
                name: "ix_patients_deleted_at",
                table: "patients");

            migrationBuilder.DropIndex(
                name: "ix_analyses_patient_id_created_at",
                table: "analyses");

            migrationBuilder.DropIndex(
                name: "ix_analyses_status",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "created_by",
                table: "patients");

            migrationBuilder.DropColumn(
                name: "deleted_at",
                table: "patients");

            migrationBuilder.DropColumn(
                name: "deleted_at",
                table: "analyses");

            migrationBuilder.CreateIndex(
                name: "IX_analyses_patient_id",
                table: "analyses",
                column: "patient_id");
        }
    }
}
