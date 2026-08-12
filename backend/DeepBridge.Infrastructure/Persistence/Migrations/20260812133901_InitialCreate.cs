using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class InitialCreate : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "patients",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    first_name = table.Column<string>(type: "character varying(100)", maxLength: 100, nullable: false),
                    last_name = table.Column<string>(type: "character varying(100)", maxLength: 100, nullable: false),
                    date_of_birth = table.Column<DateOnly>(type: "date", nullable: true),
                    sex = table.Column<string>(type: "character varying(10)", maxLength: 10, nullable: false),
                    medical_record_number = table.Column<string>(type: "character varying(50)", maxLength: 50, nullable: false),
                    symptomatic = table.Column<bool>(type: "boolean", nullable: false),
                    risk_factors = table.Column<string>(type: "text", nullable: false),
                    notes = table.Column<string>(type: "character varying(2000)", maxLength: 2000, nullable: false),
                    created_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: false),
                    updated_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_patients", x => x.id);
                });

            migrationBuilder.CreateTable(
                name: "users",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    email = table.Column<string>(type: "character varying(200)", maxLength: 200, nullable: false),
                    password_hash = table.Column<string>(type: "text", nullable: false),
                    first_name = table.Column<string>(type: "character varying(100)", maxLength: 100, nullable: false),
                    last_name = table.Column<string>(type: "character varying(100)", maxLength: 100, nullable: false),
                    role = table.Column<string>(type: "text", nullable: false),
                    created_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: false)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_users", x => x.id);
                });

            migrationBuilder.CreateTable(
                name: "analyses",
                columns: table => new
                {
                    id = table.Column<Guid>(type: "uuid", nullable: false),
                    patient_id = table.Column<Guid>(type: "uuid", nullable: false),
                    status = table.Column<string>(type: "text", nullable: false),
                    dicom_path = table.Column<string>(type: "character varying(500)", maxLength: 500, nullable: false),
                    right_d_stenosis = table.Column<double>(type: "double precision", nullable: true),
                    right_d_distal = table.Column<double>(type: "double precision", nullable: true),
                    right_d_bulb = table.Column<double>(type: "double precision", nullable: true),
                    right_nascet_percent = table.Column<int>(type: "integer", nullable: true),
                    right_ecst_percent = table.Column<int>(type: "integer", nullable: true),
                    right_severity = table.Column<string>(type: "character varying(20)", maxLength: 20, nullable: true),
                    left_d_stenosis = table.Column<double>(type: "double precision", nullable: true),
                    left_d_distal = table.Column<double>(type: "double precision", nullable: true),
                    left_d_bulb = table.Column<double>(type: "double precision", nullable: true),
                    left_nascet_percent = table.Column<int>(type: "integer", nullable: true),
                    left_ecst_percent = table.Column<int>(type: "integer", nullable: true),
                    left_severity = table.Column<string>(type: "character varying(20)", maxLength: 20, nullable: true),
                    success_probability = table.Column<double>(type: "double precision", nullable: true),
                    complication_risk = table.Column<double>(type: "double precision", nullable: true),
                    recommendation = table.Column<string>(type: "character varying(100)", maxLength: 100, nullable: true),
                    recommendation_rationale = table.Column<string>(type: "character varying(1000)", maxLength: 1000, nullable: false),
                    llm_report = table.Column<string>(type: "text", nullable: false),
                    created_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: false),
                    completed_at = table.Column<DateTime>(type: "timestamp with time zone", nullable: true)
                },
                constraints: table =>
                {
                    table.PrimaryKey("PK_analyses", x => x.id);
                    table.ForeignKey(
                        name: "FK_analyses_patients_patient_id",
                        column: x => x.patient_id,
                        principalTable: "patients",
                        principalColumn: "id",
                        onDelete: ReferentialAction.Cascade);
                });

            migrationBuilder.CreateIndex(
                name: "IX_analyses_patient_id",
                table: "analyses",
                column: "patient_id");

            migrationBuilder.CreateIndex(
                name: "IX_patients_medical_record_number",
                table: "patients",
                column: "medical_record_number",
                unique: true);

            migrationBuilder.CreateIndex(
                name: "IX_users_email",
                table: "users",
                column: "email",
                unique: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(
                name: "analyses");

            migrationBuilder.DropTable(
                name: "users");

            migrationBuilder.DropTable(
                name: "patients");
        }
    }
}
