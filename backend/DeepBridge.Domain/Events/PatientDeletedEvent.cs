namespace DeepBridge.Domain.Events;

public record PatientDeletedEvent(
    Guid PatientId,
    DateTime OccurredAt) : IDomainEvent;
