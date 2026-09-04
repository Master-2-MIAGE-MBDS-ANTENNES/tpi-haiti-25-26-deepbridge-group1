using DeepBridge.Application.DTOs;
using DeepBridge.Application.Validators;
using Xunit;

namespace DeepBridge.Application.Tests.Validators;

public class SegmentPromptRequestValidatorTests
{
    private readonly SegmentPromptRequestValidator _sut = new();

    private static SegmentPromptRequestDto ValidWithPoints() => new()
    {
        AnalysisId     = Guid.NewGuid(),
        SopInstanceUid = "1.2.3.4",
        Points         = [new SegmentPromptPointDto { X = 10, Y = 20 }],
    };

    private static SegmentPromptRequestDto ValidWithBox() => new()
    {
        AnalysisId     = Guid.NewGuid(),
        SopInstanceUid = "1.2.3.4",
        Box            = [10, 20, 100, 200],
    };

    [Fact]
    public void Valid_WithPoints_Passes()
        => Assert.True(_sut.Validate(ValidWithPoints()).IsValid);

    [Fact]
    public void Valid_WithBox_Passes()
        => Assert.True(_sut.Validate(ValidWithBox()).IsValid);

    [Fact]
    public void NoPointsAndNoBox_Fails()
    {
        var req = ValidWithPoints() with { Points = [] };
        Assert.False(_sut.Validate(req).IsValid);
    }

    [Fact]
    public void EmptySopInstanceUid_Fails()
    {
        var req = ValidWithPoints() with { SopInstanceUid = "" };
        Assert.False(_sut.Validate(req).IsValid);
    }

    [Fact]
    public void Box_WrongCount_Fails()
    {
        var req = new SegmentPromptRequestDto
        {
            AnalysisId     = Guid.NewGuid(),
            SopInstanceUid = "1.2.3.4",
            Box            = [10, 20, 100],
        };
        Assert.False(_sut.Validate(req).IsValid);
    }

    [Fact]
    public void Box_X1GreaterThanX2_Fails()
    {
        var req = new SegmentPromptRequestDto
        {
            AnalysisId     = Guid.NewGuid(),
            SopInstanceUid = "1.2.3.4",
            Box            = [200, 20, 100, 200],
        };
        Assert.False(_sut.Validate(req).IsValid);
    }

    [Fact]
    public void SegmentIndex_Zero_Fails()
    {
        var req = ValidWithPoints() with { SegmentIndex = 0 };
        Assert.False(_sut.Validate(req).IsValid);
    }
}

public class SegmentPropagateRequestValidatorTests
{
    private readonly SegmentPropagateRequestValidator _sut = new();

    private static SegmentPropagateRequestDto Valid() => new()
    {
        AnalysisId     = Guid.NewGuid(),
        SopInstanceUid = "1.2.3.4",
        Points         = [new SegmentPromptPointDto { X = 10, Y = 20 }],
        Direction      = "forward",
        SliceCount     = 16,
    };

    [Fact]
    public void Valid_Request_Passes()
        => Assert.True(_sut.Validate(Valid()).IsValid);

    [Fact]
    public void Direction_Backward_Passes()
        => Assert.True(_sut.Validate(Valid() with { Direction = "backward" }).IsValid);

    [Fact]
    public void Direction_Invalid_Fails()
        => Assert.False(_sut.Validate(Valid() with { Direction = "up" }).IsValid);

    [Fact]
    public void SliceCount_Zero_Fails()
        => Assert.False(_sut.Validate(Valid() with { SliceCount = 0 }).IsValid);

    [Fact]
    public void SliceCount_33_Fails()
        => Assert.False(_sut.Validate(Valid() with { SliceCount = 33 }).IsValid);

    [Fact]
    public void SliceCount_32_Passes()
        => Assert.True(_sut.Validate(Valid() with { SliceCount = 32 }).IsValid);

    [Fact]
    public void NoPointsAndNoBox_Fails()
        => Assert.False(_sut.Validate(Valid() with { Points = [] }).IsValid);

    [Fact]
    public void Box_InvalidCoords_Fails()
    {
        var req = Valid() with { Points = [], Box = [100, 100, 50, 50] };
        Assert.False(_sut.Validate(req).IsValid);
    }
}
