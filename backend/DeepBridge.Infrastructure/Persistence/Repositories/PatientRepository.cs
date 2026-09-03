using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using Microsoft.EntityFrameworkCore;

namespace DeepBridge.Infrastructure.Persistence.Repositories;

public class PatientRepository(AppDbContext db) : IPatientQueryRepository, IPatientCommandRepository
{
    public async Task<IReadOnlyList<Patient>> GetAllAsync(string? search, int skip, int limit, CancellationToken ct = default)
    {
        var query = db.Patients.AsQueryable();

        if (!string.IsNullOrWhiteSpace(search))
        {
            var term = search.ToLower();
            query = query.Where(p =>
                p.LastName.ToLower().Contains(term) ||
                p.FirstName.ToLower().Contains(term) ||
                p.MedicalRecordNumber.ToLower().Contains(term));
        }

        return await query
            .OrderByDescending(p => p.CreatedAt)
            .Skip(skip)
            .Take(limit)
            .ToListAsync(ct);
    }

    public Task<int> CountAsync(string? search, CancellationToken ct = default)
    {
        var query = db.Patients.AsQueryable();
        if (!string.IsNullOrWhiteSpace(search))
        {
            var term = search.ToLower();
            query = query.Where(p =>
                p.LastName.ToLower().Contains(term) ||
                p.FirstName.ToLower().Contains(term) ||
                p.MedicalRecordNumber.ToLower().Contains(term));
        }
        return query.CountAsync(ct);
    }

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
