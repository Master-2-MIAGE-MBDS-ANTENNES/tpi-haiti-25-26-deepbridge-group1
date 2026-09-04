using System;
using Microsoft.EntityFrameworkCore.Migrations;

#nullable disable

namespace DeepBridge.Infrastructure.Persistence.Migrations
{
    /// <inheritdoc />
    public partial class AddMaskRevisions : Migration
    {
        /// <inheritdoc />
        protected override void Up(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.CreateTable(
                name: "mask_revisions",
                columns: table => new
                {
                    id               = table.Column<Guid>    (type: "uuid",                        nullable: false),
                    analysis_id      = table.Column<Guid>    (type: "uuid",                        nullable: false),
                    revision_number  = table.Column<int>     (type: "integer",                     nullable: false),
                    file_name        = table.Column<string>  (type: "character varying(200)",       nullable: false, maxLength: 200),
                    author           = table.Column<string>  (type: "character varying(200)",       nullable: false, maxLength: 200),
                    created_at       = table.Column<DateTime>(type: "timestamp with time zone",     nullable: false),
                    measurements_json = table.Column<string> (type: "text",                         nullable: false),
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
                name: "ix_mask_revisions_analysis_id",
                table: "mask_revisions",
                column: "analysis_id");
        }

        /// <inheritdoc />
        protected override void Down(MigrationBuilder migrationBuilder)
        {
            migrationBuilder.DropTable(name: "mask_revisions");
        }
    }
}
