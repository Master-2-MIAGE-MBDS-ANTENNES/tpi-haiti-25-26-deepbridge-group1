using DeepBridge.Domain.Entities;
using Xunit;

namespace DeepBridge.Application.Tests.Domain;

public class PatientEntityTests
{
    [Fact]
    public void Create_SetsAllFields()
    {
        var dob = new DateOnly(1985, 6, 15);

        var patient = Patient.Create(
            firstName: "Jean",
            lastName: "Dupont",
            medicalRecordNumber: "CHU-001",
            dateOfBirth: dob,
            sex: "M",
            symptomatic: true,
            riskFactors: ["HTA", "Diabète"],
            notes: "Antécédents AVC",
            email: "jean@example.com");

        Assert.NotEqual(Guid.Empty, patient.Id);
        Assert.Equal("Jean",              patient.FirstName);
        Assert.Equal("Dupont",            patient.LastName);
        Assert.Equal("CHU-001",           patient.MedicalRecordNumber);
        Assert.Equal(dob,                 patient.DateOfBirth);
        Assert.Equal("M",                 patient.Sex);
        Assert.True(patient.Symptomatic);
        Assert.Equal(["HTA", "Diabète"],  patient.RiskFactors);
        Assert.Equal("Antécédents AVC",   patient.Notes);
        Assert.Equal("jean@example.com",  patient.Email);
        Assert.True(patient.CreatedAt > DateTime.UtcNow.AddSeconds(-5));
        // CreatedAt et UpdatedAt sont initialisés ensemble — même seconde suffit
        Assert.True(Math.Abs((patient.CreatedAt - patient.UpdatedAt).TotalMilliseconds) < 100);
    }

    [Fact]
    public void Create_WithDefaults_UsesCorrectDefaults()
    {
        var patient = Patient.Create("Marie", "Curie", "CHU-002");

        Assert.Equal("M",            patient.Sex);
        Assert.False(patient.Symptomatic);
        Assert.Empty(patient.RiskFactors);
        Assert.Equal(string.Empty,   patient.Notes);
        Assert.Null(patient.DateOfBirth);
        Assert.Null(patient.Email);
    }

    [Fact]
    public void Update_ChangesOnlyProvidedFields()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001",
            sex: "M", symptomatic: false, notes: "initial");
        var originalUpdatedAt = patient.UpdatedAt;

        // Petit délai pour que UpdatedAt change
        Thread.Sleep(10);

        patient.Update(firstName: "Pierre", notes: "modifié");

        Assert.Equal("Pierre",  patient.FirstName);
        Assert.Equal("Dupont",  patient.LastName);   // inchangé
        Assert.Equal("CHU-001", patient.MedicalRecordNumber); // inchangé
        Assert.Equal("modifié", patient.Notes);
        Assert.False(patient.Symptomatic); // inchangé
        Assert.True(patient.UpdatedAt > originalUpdatedAt);
    }

    [Fact]
    public void Update_WithAllNullFields_ChangesNothing_ExceptUpdatedAt()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001",
            sex: "F", symptomatic: true, notes: "test");
        Thread.Sleep(10);

        patient.Update();

        Assert.Equal("Jean",    patient.FirstName);
        Assert.Equal("Dupont",  patient.LastName);
        Assert.Equal("CHU-001", patient.MedicalRecordNumber);
        Assert.Equal("F",       patient.Sex);
        Assert.True(patient.Symptomatic);
        Assert.Equal("test",    patient.Notes);
    }

    [Fact]
    public void Create_GeneratesUniqueIds()
    {
        var p1 = Patient.Create("A", "B", "MRN-1");
        var p2 = Patient.Create("C", "D", "MRN-2");

        Assert.NotEqual(p1.Id, p2.Id);
    }

    [Fact]
    public void Update_RiskFactors_ReplacesEntireList()
    {
        var patient = Patient.Create("Jean", "Dupont", "CHU-001",
            riskFactors: ["HTA"]);

        patient.Update(riskFactors: ["HTA", "Diabète", "Tabac"]);

        Assert.Equal(3, patient.RiskFactors.Count);
        Assert.Contains("Tabac", patient.RiskFactors);
    }
}
