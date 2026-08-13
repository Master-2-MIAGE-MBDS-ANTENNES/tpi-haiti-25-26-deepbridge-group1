using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddSurgicalFields : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.AddColumn<bool>(
                name: "ait_avc",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "anomaly",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "anomaly_note",
                table: "analyses",
                type: "character varying(500)",
                maxLength: 500,
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "arteriography",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "cardiac_complication",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<int>(
                name: "clamping_duration_minutes",
                table: "analyses",
                type: "integer",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "complication_at_30_days",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "hematoma",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<DateOnly>(
                name: "intervention_date",
                table: "analyses",
                type: "date",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "neurological_complication",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "procedure_codes",
                table: "analyses",
                type: "character varying(500)",
                maxLength: 500,
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "re_intervention",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<bool>(
                name: "shunt_used",
                table: "analyses",
                type: "boolean",
                nullable: true);

            migrationBuilder.AddColumn<string>(
                name: "surgery_comments",
                table: "analyses",
                type: "character varying(2000)",
                maxLength: 2000,
                nullable: true);

            migrationBuilder.AddColumn<TimeOnly>(
                name: "surgery_end_time",
                table: "analyses",
                type: "time without time zone",
                nullable: true);

            migrationBuilder.AddColumn<TimeOnly>(
                name: "surgery_start_time",
                table: "analyses",
                type: "time without time zone",
                nullable: true);

            migrationBuilder.AddColumn<int>(
                name: "surgical_technique",
                table: "analyses",
                type: "integer",
                nullable: true);
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropColumn(
                name: "ait_avc",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "anomaly",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "anomaly_note",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "arteriography",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "cardiac_complication",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "clamping_duration_minutes",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "complication_at_30_days",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "hematoma",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "intervention_date",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "neurological_complication",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "procedure_codes",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "re_intervention",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "shunt_used",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "surgery_comments",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "surgery_end_time",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "surgery_start_time",
                table: "analyses");

            migrationBuilder.DropColumn(
                name: "surgical_technique",
                table: "analyses");
        }
    }
}
