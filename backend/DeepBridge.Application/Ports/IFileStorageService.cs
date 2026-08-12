namespace DeepBridge.Application.Ports;

public interface IFileStorageService
{
    Task<string> SaveDicomAsync(Guid patientId, Stream fileStream, string fileName, CancellationToken ct = default);
}
