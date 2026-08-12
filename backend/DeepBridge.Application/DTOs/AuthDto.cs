namespace DeepBridge.Application.DTOs;

public record LoginRequest(string Email, string Password);
public record LoginResponse(string AccessToken, string TokenType, string Role, string Email);
