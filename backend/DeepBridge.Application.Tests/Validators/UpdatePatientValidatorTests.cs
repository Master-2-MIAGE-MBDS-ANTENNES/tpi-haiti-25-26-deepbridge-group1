using DeepBridge.Application.DTOs;
using DeepBridge.Application.Validators;
using Xunit;

namespace DeepBridge.Application.Tests.Validators;

public class UpdatePatientValidatorTests
{
    private readonly UpdatePatientValidator _validator = new();

    private bool HasErrorFor(UpdatePatientRequest req, string propertyName)
    {
        var result = _validator.Validate(req);
        return result.Errors.Any(e => e.PropertyName == propertyName);
    }

    [Fact]
    public void AllNullFields_PassesValidation()
    {
        var req    = new UpdatePatientRequest(null, null, null, null, null, null, null, null, null);
        var result = _validator.Validate(req);
        Assert.True(result.IsValid);
    }

    [Fact]
    public void ValidPartialUpdate_PassesValidation()
    {
        var req    = new UpdatePatientRequest("Pierre", null, null, "1990-01-15", "F", null, null, null, null);
        var result = _validator.Validate(req);
        Assert.True(result.IsValid);
    }

    [Fact]
    public void InvalidDateFormat_FailsValidation()
        => Assert.True(HasErrorFor(
            new UpdatePatientRequest(null, null, null, "15/01/1990", null, null, null, null, null),
            "DateOfBirth"));

    [Fact]
    public void InvalidSex_FailsValidation()
        => Assert.True(HasErrorFor(
            new UpdatePatientRequest(null, null, null, null, "male", null, null, null, null),
            "Sex"));

    [Fact]
    public void NullSex_PassesValidation()
        => Assert.False(HasErrorFor(
            new UpdatePatientRequest(null, null, null, null, null, null, null, null, null),
            "Sex"));

    [Fact]
    public void InvalidEmail_FailsValidation()
        => Assert.True(HasErrorFor(
            new UpdatePatientRequest(null, null, null, null, null, null, null, null, "pas-un-email"),
            "Email"));

    [Fact]
    public void TooLongFirstName_FailsValidation()
        => Assert.True(HasErrorFor(
            new UpdatePatientRequest(new string('A', 101), null, null, null, null, null, null, null, null),
            "FirstName"));
}
