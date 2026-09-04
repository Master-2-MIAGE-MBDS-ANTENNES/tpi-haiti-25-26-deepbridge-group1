using System.Diagnostics.Metrics;
using DeepBridge.Application.Ports;

namespace DeepBridge.Infrastructure.Metrics;

public sealed class AnalysisQueueMetrics : IQueueMetrics, IDisposable
{
    private readonly Meter _meter = new("DeepBridge.Analysis", "1.0");
    private readonly UpDownCounter<long> _queueDepth;
    private readonly Counter<long>       _failures;
    private readonly Histogram<double>   _duration;

    public AnalysisQueueMetrics()
    {
        _queueDepth = _meter.CreateUpDownCounter<long>(
            "analysis.queue.depth",
            description: "Nombre d'analyses en attente dans la file");
        _failures = _meter.CreateCounter<long>(
            "analysis.processing.failures",
            description: "Nombre total d'analyses échouées");
        _duration = _meter.CreateHistogram<double>(
            "analysis.processing.duration",
            unit: "s",
            description: "Durée de traitement d'une analyse (de la mise en file à la complétion)");
    }

    public void RecordEnqueued()              => _queueDepth.Add(1);
    public void RecordDequeued()              => _queueDepth.Add(-1);
    public void RecordFailed()                => _failures.Add(1);
    public void RecordCompleted(TimeSpan d)   => _duration.Record(d.TotalSeconds);

    public void Dispose() => _meter.Dispose();
}
