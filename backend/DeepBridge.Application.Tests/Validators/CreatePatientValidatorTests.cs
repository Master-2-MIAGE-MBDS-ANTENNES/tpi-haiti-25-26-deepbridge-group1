using DeepBridge.Application.DTOs;
using DeepBridge.Application.Validators;
using Xunit;

namespace DeepBridge.Application.Tests.Validators;

public class CreatePatientValidatorTests
{
    private readonly CreatePatientValidator _validator = new();

    private static CreatePatientRequest Valid() => new(
        FirstName:           "Jean",
        LastName:            "Dupont",
        MedicalRecordNumber: "CHU-001",
        DateOfBirth:         "1985-06-15",
        Sex:                 "M",
        Symptomatic:         false,
        RiskFactors:         [],
        Notes:               "",
        Email:               null);

    private bool HasErrorFor(CreatePatientRequest req, string propertyName)
    {
        var result = _validator.Validate(req);
        return result.Errors.Any(e => e.PropertyName == propertyName);
    }

    [Fact]
    public void ValidRequest_PassesValidation()
    {
        var result = _validator.Validate(Valid());
        Assert.True(result.IsValid);
    }

    [Fact]
    public void EmptyFirstName_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { FirstName = "" }, "FirstName"));

    [Fact]
    public void EmptyLastName_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { LastName = "" }, "LastName"));

    [Fact]
    public void EmptyMrn_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { MedicalRecordNumber = "" }, "MedicalRecordNumber"));

    [Fact]
    public void TooLongFirstName_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { FirstName = new string('A', 101) }, "FirstName"));

    [Fact]
    public void InvalidDateFormat_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { DateOfBirth = "15-06-1985" }, "DateOfBirth"));

    [Fact]
    public void InvalidDateFormat_SlashSeparated_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { DateOfBirth = "1985/06/15" }, "DateOfBirth"));

    [Fact]
    public void NullDateOfBirth_PassesValidation()
        => Assert.False(HasErrorFor(Valid() with { DateOfBirth = null }, "DateOfBirth"));

    [Theory]
    [InlineData("M")]
    [InlineData("F")]
    [InlineData("Other")]
    public void ValidSex_PassesValidation(string sex)
        => Assert.False(HasErrorFor(Valid() with { Sex = sex }, "Sex"));

    [Theory]
    [InlineData("male")]
    [InlineData("femme")]
    [InlineData("X")]
    public void InvalidSex_FailsValidation(string sex)
        => Assert.True(HasErrorFor(Valid() with { Sex = sex }, "Sex"));

    [Fact]
    public void NullSex_PassesValidation()
        => Assert.False(HasErrorFor(Valid() with { Sex = null }, "Sex"));

    [Fact]
    public void ValidEmail_PassesValidation()
        => Assert.False(HasErrorFor(Valid() with { Email = "patient@chu-nice.fr" }, "Email"));

    [Fact]
    public void InvalidEmail_FailsValidation()
        => Assert.True(HasErrorFor(Valid() with { Email = "not-an-email" }, "Email"));

    [Fact]
    public void NullEmail_PassesValidation()
        => Assert.False(HasErrorFor(Valid() with { Email = null }, "Email"));

    [Fact]
    public void TooLongEmail_FailsValidation()
    {
        // Limite = 254 ; 247 + "@test.fr" (8) = 255 chars → dépasse
        var email = new string('a', 247) + "@test.fr";
        Assert.True(HasErrorFor(Valid() with { Email = email }, "Email"));
    }
}
