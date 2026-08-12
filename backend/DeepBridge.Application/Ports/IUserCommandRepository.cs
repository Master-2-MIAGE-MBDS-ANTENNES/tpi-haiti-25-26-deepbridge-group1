using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IUserCommandRepository
{
    Task AddAsync(User user, CancellationToken ct = default);
}
