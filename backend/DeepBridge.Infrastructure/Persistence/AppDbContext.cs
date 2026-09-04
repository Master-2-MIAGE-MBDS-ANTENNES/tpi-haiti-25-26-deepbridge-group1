using DeepBridge.Domain.Entities;
using DeepBridge.Domain.ValueObjects;
using Microsoft.EntityFrameworkCore;
using System.Text.Json;

namespace DeepBridge.Infrastructure.Persistence;

public class AppDbContext(DbContextOptions<AppDbContext> options) : DbContext(options)
{
    public DbSet<Patient>       Patients       => Set<Patient>();
    public DbSet<Analysis>      Analyses       => Set<Analysis>();
    public DbSet<User>          Users          => Set<User>();
    public DbSet<MaskRevision>  MaskRevisions  => Set<MaskRevision>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.ApplyConfigurationsFromAssembly(typeof(AppDbContext).Assembly);
    }
}
