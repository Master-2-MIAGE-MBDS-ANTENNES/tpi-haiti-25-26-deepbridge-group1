namespace DeepBridge.Application.Ports;

public interface IQueueMetrics
{
    void RecordEnqueued();
    void RecordDequeued();
    void RecordCompleted(TimeSpan duration);
    void RecordFailed();
}
