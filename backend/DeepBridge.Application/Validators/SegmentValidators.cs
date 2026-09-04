using DeepBridge.Application.DTOs;
using FluentValidation;

namespace DeepBridge.Application.Validators;

public class SegmentPromptRequestValidator : AbstractValidator<SegmentPromptRequestDto>
{
    public SegmentPromptRequestValidator()
    {
        RuleFor(x => x.SopInstanceUid).NotEmpty().MaximumLength(128);
        RuleFor(x => x.SegmentIndex).GreaterThanOrEqualTo(1);

        RuleFor(x => x)
            .Must(x => x.Points.Count > 0 || x.Box is not null)
            .WithName("Points")
            .WithMessage("Au moins un point ou une boîte (box) est requis.");

        When(x => x.Box is not null, () =>
        {
            RuleFor(x => x.Box!)
                .Must(b => b.Count == 4)
                .WithName("Box")
                .WithMessage("Box doit contenir exactement 4 valeurs [x1, y1, x2, y2].");

            RuleFor(x => x.Box!)
                .Must(b => b.Count == 4 && b[0] < b[2] && b[1] < b[3])
                .WithName("Box")
                .WithMessage("Box invalide : x1 doit être < x2 et y1 doit être < y2.");
        });
    }
}

public class SegmentPropagateRequestValidator : AbstractValidator<SegmentPropagateRequestDto>
{
    private static readonly string[] ValidDirections = ["forward", "backward"];

    public SegmentPropagateRequestValidator()
    {
        RuleFor(x => x.SopInstanceUid).NotEmpty().MaximumLength(128);
        RuleFor(x => x.SegmentIndex).GreaterThanOrEqualTo(1);
        RuleFor(x => x.SliceCount).InclusiveBetween(1, 32);
        RuleFor(x => x.Direction)
            .Must(d => ValidDirections.Contains(d))
            .WithMessage("Direction doit être 'forward' ou 'backward'.");

        RuleFor(x => x)
            .Must(x => x.Points.Count > 0 || x.Box is not null)
            .WithName("Points")
            .WithMessage("Au moins un point ou une boîte (box) est requis.");

        When(x => x.Box is not null, () =>
        {
            RuleFor(x => x.Box!)
                .Must(b => b.Count == 4)
                .WithName("Box")
                .WithMessage("Box doit contenir exactement 4 valeurs [x1, y1, x2, y2].");

            RuleFor(x => x.Box!)
                .Must(b => b.Count == 4 && b[0] < b[2] && b[1] < b[3])
                .WithName("Box")
                .WithMessage("Box invalide : x1 doit être < x2 et y1 doit être < y2.");
        });
    }
}
