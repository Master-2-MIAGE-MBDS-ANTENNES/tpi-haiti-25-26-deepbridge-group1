namespace DeepBridge.Domain.Events;

public record AnalysisCompletedEvent(
    Guid AnalysisId,
    Guid PatientId,
    DateTime OccurredAt) : IDomainEvent;
