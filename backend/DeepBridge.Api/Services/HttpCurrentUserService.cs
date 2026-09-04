using DeepBridge.Application.Ports;
using System.Security.Claims;

namespace DeepBridge.Api.Services;

public class HttpCurrentUserService(IHttpContextAccessor accessor) : ICurrentUserService
{
    private ClaimsPrincipal? User => accessor.HttpContext?.User;

    public string UserId   => User?.FindFirst("sub")?.Value
                           ?? User?.FindFirst(ClaimTypes.NameIdentifier)?.Value
                           ?? "anonymous";

    public string UserName => User?.FindFirst("preferred_username")?.Value
                           ?? User?.Identity?.Name
                           ?? "anonymous";

    public bool IsAdmin    => User?.IsInRole("admin") ?? false;
}
