using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class PatientRepository(AppDbContext db) : IPatientQueryRepository, IPatientCommandRepository
{
    public async Task<IReadOnlyList<Patient>> GetAllAsync(string? search, int skip, int limit, string? userId = null, CancellationToken ct = default) =>
        await db.Patients
            .Where(p => (userId == null || p.CreatedBy == userId)
                     && (search == null
                         || EF.Functions.ILike(p.FirstName, $"%{search}%")
                         || EF.Functions.ILike(p.LastName, $"%{search}%")
                         || EF.Functions.ILike(p.MedicalRecordNumber, $"%{search}%")))
            .OrderByDescending(p => p.CreatedAt)
            .Skip(skip).Take(limit)
            .ToListAsync(ct);

    public async Task<int> CountAsync(string? search, string? userId = null, CancellationToken ct = default) =>
        await db.Patients
            .CountAsync(p => (userId == null || p.CreatedBy == userId)
                          && (search == null
                              || EF.Functions.ILike(p.FirstName, $"%{search}%")
                              || EF.Functions.ILike(p.LastName, $"%{search}%")
                              || EF.Functions.ILike(p.MedicalRecordNumber, $"%{search}%")), ct);

    public Task<Patient?> GetByIdAsync(Guid id, CancellationToken ct = default) =>
        db.Patients.FirstOrDefaultAsync(p => p.Id == id, ct);

    public Task<bool> ExistsByMedicalRecordNumberAsync(string mrn, CancellationToken ct = default) =>
        db.Patients.AnyAsync(p => p.MedicalRecordNumber == mrn, ct);

    public async Task AddAsync(Patient patient, CancellationToken ct = default)
    {
        await db.Patients.AddAsync(patient, ct);
        await db.SaveChangesAsync(ct);
    }

    public async Task UpdateAsync(Patient patient, CancellationToken ct = default)
    {
        db.Patients.Update(patient);
        await db.SaveChangesAsync(ct);
    }

    public async Task DeleteAsync(Patient patient, CancellationToken ct = default)
    {
        patient.SoftDelete();
        db.Patients.Update(patient);
        await db.SaveChangesAsync(ct);
    }
}
