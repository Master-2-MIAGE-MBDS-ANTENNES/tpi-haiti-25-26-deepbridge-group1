using DeepBridge.Domain.Events;

namespace DeepBridge.Domain.Entities;

public class Patient
{
    public Guid Id { get; private set; }
    public string FirstName { get; private set; } = string.Empty;
    public string LastName { get; private set; } = string.Empty;
    public DateOnly? DateOfBirth { get; private set; }
    public string Sex { get; private set; } = string.Empty;
    public string MedicalRecordNumber { get; private set; } = string.Empty;
    public bool Symptomatic { get; private set; }
    public List<string> RiskFactors { get; private set; } = [];
    public string Notes { get; private set; } = string.Empty;
    public string? Email { get; private set; }
    public DateTime CreatedAt { get; private set; }
    public DateTime UpdatedAt { get; private set; }
    public DateTime? DeletedAt { get; private set; }
    public string? CreatedBy { get; private set; }

    private readonly List<IDomainEvent> _domainEvents = [];
    public IReadOnlyList<IDomainEvent> DomainEvents => _domainEvents.AsReadOnly();
    public void ClearDomainEvents() => _domainEvents.Clear();

    private Patient() { }

    public void SoftDelete()
    {
        DeletedAt = DateTime.UtcNow;
        _domainEvents.Add(new PatientDeletedEvent(Id, DeletedAt.Value));
    }

    public static Patient Create(
        string firstName,
        string lastName,
        string medicalRecordNumber,
        DateOnly? dateOfBirth = null,
        string sex = "M",
        bool symptomatic = false,
        List<string>? riskFactors = null,
        string notes = "",
        string? email = null,
        string? createdBy = null)
    {
        return new Patient
        {
            Id = Guid.NewGuid(),
            FirstName = firstName,
            LastName = lastName,
            MedicalRecordNumber = medicalRecordNumber,
            DateOfBirth = dateOfBirth,
            Sex = sex,
            Symptomatic = symptomatic,
            RiskFactors = riskFactors ?? [],
            Notes = notes,
            Email = email,
            CreatedAt = DateTime.UtcNow,
            UpdatedAt = DateTime.UtcNow,
            CreatedBy = createdBy,
        };
    }

    public void Update(
        string? firstName = null,
        string? lastName = null,
        string? medicalRecordNumber = null,
        DateOnly? dateOfBirth = null,
        string? sex = null,
        bool? symptomatic = null,
        List<string>? riskFactors = null,
        string? notes = null,
        string? email = null)
    {
        if (firstName is not null) FirstName = firstName;
        if (lastName is not null) LastName = lastName;
        if (medicalRecordNumber is not null) MedicalRecordNumber = medicalRecordNumber;
        if (dateOfBirth is not null) DateOfBirth = dateOfBirth;
        if (sex is not null) Sex = sex;
        if (symptomatic is not null) Symptomatic = symptomatic.Value;
        if (riskFactors is not null) RiskFactors = riskFactors;
        if (notes is not null) Notes = notes;
        if (email is not null) Email = email;
        UpdatedAt = DateTime.UtcNow;
    }
}
