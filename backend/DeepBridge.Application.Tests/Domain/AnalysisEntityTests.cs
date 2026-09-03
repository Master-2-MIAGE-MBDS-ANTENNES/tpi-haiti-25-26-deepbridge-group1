using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using Xunit;

namespace DeepBridge.Application.Tests.Domain;

public class AnalysisEntityTests
{
    private static readonly Guid PatientId = Guid.NewGuid();
    private const string DicomPath = "/data/uploads/dicom/patient1/serie1";

    [Fact]
    public void Create_StartsWithPendingStatus()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);

        Assert.Equal(AnalysisStatus.Pending, analysis.Status);
        Assert.NotEqual(Guid.Empty,          analysis.Id);
        Assert.Equal(PatientId,              analysis.PatientId);
        Assert.Equal(DicomPath,              analysis.DicomPath);
        Assert.Equal(ModelVariant.Base,      analysis.ModelVariant);
        Assert.Null(analysis.RightCarotid);
        Assert.Null(analysis.LeftCarotid);
        Assert.Null(analysis.ErrorMessage);
        Assert.Null(analysis.CompletedAt);
        Assert.Empty(analysis.Warnings);
    }

    [Fact]
    public void Create_WithFineTuned_SetsVariant()
    {
        var analysis = Analysis.Create(PatientId, DicomPath, ModelVariant.FineTuned);

        Assert.Equal(ModelVariant.FineTuned, analysis.ModelVariant);
    }

    [Fact]
    public void MarkRunning_ChangesStatusToRunning()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.MarkRunning();

        Assert.Equal(AnalysisStatus.Running, analysis.Status);
    }

    [Fact]
    public void Fail_ChangesStatusToFailed_AndStoresMessage()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.MarkRunning();

        analysis.Fail("Segmentation impossible : série trop courte");

        Assert.Equal(AnalysisStatus.Failed,                          analysis.Status);
        Assert.Equal("Segmentation impossible : série trop courte",  analysis.ErrorMessage);
        Assert.NotNull(analysis.CompletedAt);
    }

    [Fact]
    public void Fail_WithNullMessage_StoresNull()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.Fail();

        Assert.Equal(AnalysisStatus.Failed, analysis.Status);
        Assert.Null(analysis.ErrorMessage);
    }

    [Fact]
    public void MarkPending_ResetsStatusAndClearsError()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.Fail("erreur transitoire");

        analysis.MarkPending();

        Assert.Equal(AnalysisStatus.Pending, analysis.Status);
        Assert.Null(analysis.ErrorMessage);
    }

    [Fact]
    public void Complete_SetsAllResultFields()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.MarkRunning();

        var rightCarotid = new StenosisResult(2.1, 5.2, 6.0, 60, 65, "moderate");
        var leftCarotid  = new StenosisResult(1.5, 5.0, 5.8, 30, 35, "mild");

        analysis.Complete(
            rightCarotid:            rightCarotid,
            leftCarotid:             leftCarotid,
            successProbability:      0.84,
            complicationRisk:        0.05,
            recommendation:          "surgery",
            recommendationRationale: "NASCET 60% côté droit, chirurgie recommandée",
            llmReport:               "# Rapport\n...",
            modelRequested:          "base",
            modelUsed:               "base",
            warnings:                []);

        Assert.Equal(AnalysisStatus.Completed,                       analysis.Status);
        Assert.Equal(rightCarotid,                                   analysis.RightCarotid);
        Assert.Equal(leftCarotid,                                     analysis.LeftCarotid);
        Assert.Equal(0.84,                                           analysis.SuccessProbability);
        Assert.Equal(0.05,                                           analysis.ComplicationRisk);
        Assert.Equal("surgery",                                      analysis.Recommendation);
        Assert.Equal("NASCET 60% côté droit, chirurgie recommandée", analysis.RecommendationRationale);
        Assert.Equal("# Rapport\n...",                               analysis.LlmReport);
        Assert.Equal("base",                                         analysis.ModelRequested);
        Assert.Equal("base",                                         analysis.ModelUsed);
        Assert.Empty(analysis.Warnings);
        Assert.NotNull(analysis.CompletedAt);
        Assert.Null(analysis.ErrorMessage);
    }

    [Fact]
    public void Complete_WithFallback_StoresWarnings()
    {
        var analysis = Analysis.Create(PatientId, DicomPath, ModelVariant.FineTuned);
        analysis.MarkRunning();

        analysis.Complete(
            rightCarotid:            null,
            leftCarotid:             null,
            successProbability:      0.0,
            complicationRisk:        0.0,
            recommendation:          "monitoring",
            recommendationRationale: "",
            llmReport:               "",
            modelRequested:          "finetuned",
            modelUsed:               "base",
            warnings:                ["Poids fine-tuned introuvables, repli sur base"]);

        Assert.Equal("finetuned",                                      analysis.ModelRequested);
        Assert.Equal("base",                                           analysis.ModelUsed);
        Assert.Single(analysis.Warnings);
        Assert.Contains("repli sur base",                              analysis.Warnings[0]);
    }

    [Fact]
    public void Complete_WithNullCarotids_IsValid()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.MarkRunning();

        analysis.Complete(null, null, 0, 0, "monitoring", "", "");

        Assert.Equal(AnalysisStatus.Completed, analysis.Status);
        Assert.Null(analysis.RightCarotid);
        Assert.Null(analysis.LeftCarotid);
    }

    [Fact]
    public void StateMachine_FullHappyPath()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);

        Assert.Equal(AnalysisStatus.Pending,    analysis.Status);
        analysis.MarkRunning();
        Assert.Equal(AnalysisStatus.Running,    analysis.Status);
        analysis.Complete(null, null, 0, 0, "monitoring", "", "");
        Assert.Equal(AnalysisStatus.Completed,  analysis.Status);
    }

    [Fact]
    public void StateMachine_FailAndRecover()
    {
        var analysis = Analysis.Create(PatientId, DicomPath);
        analysis.MarkRunning();
        analysis.Fail("crash");
        Assert.Equal(AnalysisStatus.Failed,  analysis.Status);

        analysis.MarkPending();
        Assert.Equal(AnalysisStatus.Pending, analysis.Status);
        Assert.Null(analysis.ErrorMessage);

        analysis.MarkRunning();
        analysis.Complete(null, null, 0, 0, "monitoring", "", "");
        Assert.Equal(AnalysisStatus.Completed, analysis.Status);
    }
}
