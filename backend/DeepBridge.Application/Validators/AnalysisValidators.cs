using DeepBridge.Application.DTOs;
using FluentValidation;

namespace DeepBridge.Application.Validators;

public class CreateAnalysisValidator : AbstractValidator<CreateAnalysisRequest>
{
    public CreateAnalysisValidator()
    {
        RuleFor(x => x.PatientId).NotEmpty().Must(id => Guid.TryParse(id, out _)).WithMessage("PatientId must be a valid GUID");
        RuleFor(x => x.DicomPath).NotEmpty().MaximumLength(500);
    }
}
