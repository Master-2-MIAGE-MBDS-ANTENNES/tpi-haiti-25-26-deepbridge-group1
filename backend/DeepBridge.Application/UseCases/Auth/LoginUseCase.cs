using DeepBridge.Application.DTOs;
using DeepBridge.Application.Ports;

namespace DeepBridge.Application.UseCases.Auth;

public class LoginUseCase(IUserQueryRepository userRepo, IJwtTokenService jwt, IPasswordHasher hasher)
{
    public async Task<LoginResponse?> ExecuteAsync(LoginRequest req, CancellationToken ct = default)
    {
        var user = await userRepo.GetByEmailAsync(req.Email.ToLowerInvariant(), ct);
        if (user is null) return null;
        if (!hasher.Verify(req.Password, user.PasswordHash)) return null;

        var token = jwt.GenerateToken(user);
        return new LoginResponse(token, "Bearer", user.Role.ToString(), user.Email);
    }
}
