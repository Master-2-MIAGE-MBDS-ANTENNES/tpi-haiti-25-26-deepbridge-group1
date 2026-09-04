namespace DeepBridge.Application.DTOs;

public record ExportAnalysesRequest(
    string? PatientId,
    string? Status,
    string? From,    // ISO8601
    string? To,      // ISO8601
    string Format = "csv");  // "csv" | "json"
