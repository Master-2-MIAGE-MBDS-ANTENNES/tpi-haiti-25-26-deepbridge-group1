using DeepBridge.Application.DTOs;
using FluentValidation;

namespace DeepBridge.Application.Validators;

public class CreatePatientValidator : AbstractValidator<CreatePatientRequest>
{
    public CreatePatientValidator()
    {
        RuleFor(x => x.FirstName).NotEmpty().MaximumLength(100);
        RuleFor(x => x.LastName).NotEmpty().MaximumLength(100);
        RuleFor(x => x.MedicalRecordNumber).NotEmpty().MaximumLength(50);
        RuleFor(x => x.Sex).Must(s => s is null or "M" or "F" or "Other").WithMessage("Sex must be M, F or Other");
        RuleFor(x => x.DateOfBirth).Must(BeValidDate).When(x => x.DateOfBirth is not null)
            .WithMessage("DateOfBirth must be yyyy-MM-dd");
        RuleFor(x => x.Email).EmailAddress().MaximumLength(254).When(x => x.Email is not null);
    }

    private static bool BeValidDate(string? value) =>
        DateOnly.TryParseExact(value, "yyyy-MM-dd", out _);
}

public class UpdatePatientValidator : AbstractValidator<UpdatePatientRequest>
{
    public UpdatePatientValidator()
    {
        RuleFor(x => x.FirstName).MaximumLength(100).When(x => x.FirstName is not null);
        RuleFor(x => x.LastName).MaximumLength(100).When(x => x.LastName is not null);
        RuleFor(x => x.MedicalRecordNumber).MaximumLength(50).When(x => x.MedicalRecordNumber is not null);
        RuleFor(x => x.Sex).Must(s => s is "M" or "F" or "Other").When(x => x.Sex is not null)
            .WithMessage("Sex must be M, F or Other");
        RuleFor(x => x.DateOfBirth).Must(BeValidDate).When(x => x.DateOfBirth is not null)
            .WithMessage("DateOfBirth must be yyyy-MM-dd");
        RuleFor(x => x.Email).EmailAddress().MaximumLength(254).When(x => x.Email is not null);
    }

    private static bool BeValidDate(string? value) =>
        DateOnly.TryParseExact(value, "yyyy-MM-dd", out _);
}
