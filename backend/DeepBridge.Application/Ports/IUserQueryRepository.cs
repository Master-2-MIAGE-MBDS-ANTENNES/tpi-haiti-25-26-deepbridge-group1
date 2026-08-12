using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IUserQueryRepository
{
    Task<User?> GetByEmailAsync(string email, CancellationToken ct = default);
}
