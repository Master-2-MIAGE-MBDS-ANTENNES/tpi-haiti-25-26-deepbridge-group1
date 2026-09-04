using DeepBridge.Application.Common;
using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;
using DeepBridge.Domain.Entities;
using DeepBridge.Domain.Enums;
using DeepBridge.Domain.ValueObjects;
using DeepBridge.Infrastructure.BackgroundJobs;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using Moq;
using Xunit;

namespace DeepBridge.Infrastructure.Tests.BackgroundJobs;

public class AnalysisProcessorServiceTests
{
    private static (AnalysisProcessorService Sut, Mock<IServiceScopeFactory> ScopeFactory)
        BuildSut(
            Mock<IAnalysisQueryRepository>   query,
            Mock<IAnalysisCommandRepository> cmd,
            Mock<IAnalysisEngine>            engine,
            Mock<IPatientQueryRepository>    patientRepo,
            Mock<IEmailService>              emailSvc)
    {
        var scopeFactory     = new Mock<IServiceScopeFactory>();
        var scope            = new Mock<IServiceScope>();
        var serviceProvider  = new Mock<IServiceProvider>();

        scopeFactory.Setup(f => f.CreateScope()).Returns(scope.Object);
        scope.Setup(s => s.ServiceProvider).Returns(serviceProvider.Object);

        serviceProvider.Setup(sp => sp.GetService(typeof(IAnalysisQueryRepository)))  .Returns(query.Object);
        serviceProvider.Setup(sp => sp.GetService(typeof(IAnalysisCommandRepository))).Returns(cmd.Object);
        serviceProvider.Setup(sp => sp.GetService(typeof(IAnalysisEngine)))            .Returns(engine.Object);
        serviceProvider.Setup(sp => sp.GetService(typeof(IPatientQueryRepository)))   .Returns(patientRepo.Object);
        serviceProvider.Setup(sp => sp.GetService(typeof(IEmailService)))              .Returns(emailSvc.Object);

        var sut = new AnalysisProcessorService(
            scopeFactory.Object,
            NullLogger<AnalysisProcessorService>.Instance,
            new NullQueueMetrics());

        return (sut, scopeFactory);
    }

    [Fact]
    public async Task ProcessAsync_AnalysisNotFound_DoesNothing()
    {
        var query      = new Mock<IAnalysisQueryRepository>();
        var cmd        = new Mock<IAnalysisCommandRepository>();
        var engine     = new Mock<IAnalysisEngine>();
        var patientRepo= new Mock<IPatientQueryRepository>();
        var emailSvc   = new Mock<IEmailService>();

        query.Setup(r => r.GetByIdAsync(It.IsAny<Guid>(), It.IsAny<CancellationToken>()))
             .ReturnsAsync((Analysis?)null);

        var (sut, _) = BuildSut(query, cmd, engine, patientRepo, emailSvc);

        sut.TryEnqueue(Guid.NewGuid());

        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        await sut.StartAsync(cts.Token);
        await Task.Delay(500, CancellationToken.None);
        await sut.StopAsync(CancellationToken.None);

        engine.Verify(e => e.AnalyzeAsync(
            It.IsAny<Guid>(), It.IsAny<Guid>(), It.IsAny<string>(),
            It.IsAny<ModelVariant>(), It.IsAny<CancellationToken>()), Times.Never);
    }

    [Fact]
    public async Task ProcessAsync_EngineSucceeds_MarksCompleted()
    {
        var analysisId = Guid.NewGuid();
        var patientId  = Guid.NewGuid();
        var analysis   = Analysis.Create(patientId, "/data/dicom/s1");

        var query       = new Mock<IAnalysisQueryRepository>();
        var cmd         = new Mock<IAnalysisCommandRepository>();
        var engine      = new Mock<IAnalysisEngine>();
        var patientRepo = new Mock<IPatientQueryRepository>();
        var emailSvc    = new Mock<IEmailService>();

        query.Setup(r => r.GetByIdAsync(analysis.Id, It.IsAny<CancellationToken>()))
             .ReturnsAsync(analysis);
        patientRepo.Setup(r => r.GetByIdAsync(patientId, It.IsAny<CancellationToken>()))
             .ReturnsAsync((Patient?)null);

        engine.Setup(e => e.AnalyzeAsync(
                analysis.Id, patientId, "/data/dicom/s1",
                It.IsAny<ModelVariant>(), It.IsAny<CancellationToken>()))
              .ReturnsAsync(new AnalysisEngineResult(
                  null, null, 0.9, 0.1, "surveillance", "Sténose modérée", "Rapport LLM"));

        var (sut, _) = BuildSut(query, cmd, engine, patientRepo, emailSvc);

        sut.TryEnqueue(analysis.Id);

        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        await sut.StartAsync(cts.Token);
        await Task.Delay(800, CancellationToken.None);
        await sut.StopAsync(CancellationToken.None);

        // UpdateAsync est appelé deux fois : une fois après MarkRunning, une fois après Complete.
        // On vérifie que la dernière mise à jour porte bien le statut Completed (au moins une fois).
        cmd.Verify(c => c.UpdateAsync(
            It.Is<Analysis>(a => a.Status == AnalysisStatus.Completed),
            It.IsAny<CancellationToken>()), Times.AtLeastOnce);
    }

    [Fact]
    public async Task ProcessAsync_EngineFails_MarksFailedWithMessage()
    {
        var patientId = Guid.NewGuid();
        var analysis  = Analysis.Create(patientId, "/data/dicom/s1");

        var query       = new Mock<IAnalysisQueryRepository>();
        var cmd         = new Mock<IAnalysisCommandRepository>();
        var engine      = new Mock<IAnalysisEngine>();
        var patientRepo = new Mock<IPatientQueryRepository>();
        var emailSvc    = new Mock<IEmailService>();

        query.Setup(r => r.GetByIdAsync(analysis.Id, It.IsAny<CancellationToken>()))
             .ReturnsAsync(analysis);
        engine.Setup(e => e.AnalyzeAsync(
                It.IsAny<Guid>(), It.IsAny<Guid>(), It.IsAny<string>(),
                It.IsAny<ModelVariant>(), It.IsAny<CancellationToken>()))
              .ThrowsAsync(new HttpRequestException("Connection refused"));

        var (sut, _) = BuildSut(query, cmd, engine, patientRepo, emailSvc);

        sut.TryEnqueue(analysis.Id);

        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(3));
        await sut.StartAsync(cts.Token);
        await Task.Delay(800, CancellationToken.None);
        await sut.StopAsync(CancellationToken.None);

        cmd.Verify(c => c.UpdateAsync(
            It.Is<Analysis>(a => a.Status == AnalysisStatus.Failed),
            It.IsAny<CancellationToken>()), Times.AtLeastOnce);
    }

    [Fact]
    public void TryEnqueue_QueueFull_DoesNotThrow()
    {
        var query       = new Mock<IAnalysisQueryRepository>();
        var cmd         = new Mock<IAnalysisCommandRepository>();
        var engine      = new Mock<IAnalysisEngine>();
        var patientRepo = new Mock<IPatientQueryRepository>();
        var emailSvc    = new Mock<IEmailService>();

        // Ne pas démarrer le service — la queue reste pleine
        var (sut, _) = BuildSut(query, cmd, engine, patientRepo, emailSvc);

        // Remplir la queue au-delà de la capacité (DropWrite) : ne doit pas lever d'exception.
        // Le channel utilise FullMode = DropWrite : TryWrite retourne toujours true côté writer,
        // les items excédentaires sont silencieusement ignorés.
        var ex = Record.Exception(() =>
        {
            for (var i = 0; i < 600; i++) sut.TryEnqueue(Guid.NewGuid());
        });
        Assert.Null(ex);
    }
}

file sealed class NullQueueMetrics : IQueueMetrics
{
    public void RecordEnqueued()            { }
    public void RecordDequeued()            { }
    public void RecordCompleted(TimeSpan _) { }
    public void RecordFailed()              { }
}
