using DeepBridge.Domain.Entities;

namespace DeepBridge.Application.Ports;

public interface IJwtTokenService
{
    string GenerateToken(User user);
}
