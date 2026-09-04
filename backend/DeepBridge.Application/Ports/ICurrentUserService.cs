namespace DeepBridge.Application.Ports;

public interface ICurrentUserService
{
    string UserId   { get; }
    string UserName { get; }
    bool   IsAdmin  { get; }
}
