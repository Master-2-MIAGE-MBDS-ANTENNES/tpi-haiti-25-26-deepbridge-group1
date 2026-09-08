namespace DeepBridge.Application.DTOs;

public record DashboardSummaryDto(
    int TotalPatients,
    int TotalAnalyses,
    DashboardStatusCountsDto AnalysesByStatus,
    double SuccessRate,
    double? AvgCompletionTimeSeconds);

public record DashboardStatusCountsDto(
    int Pending,
    int Running,
    int Completed,
    int Failed);

public record DashboardTrendsDto(
    string Period,
    IReadOnlyList<DashboardTrendPointDto> Points);

public record DashboardTrendPointDto(
    string Date,
    int Total,
    int Completed,
    int Failed);

public record DashboardStenosisDistributionDto(
    DashboardStenosisSideDto Right,
    DashboardStenosisSideDto Left,
    double? AvgNascetRight,
    double? AvgNascetLeft);

public record DashboardStenosisSideDto(
    int Mild,
    int Moderate,
    int Severe);

public record DashboardQueueDto(
    int Pending,
    int Running,
    bool MlWorkerReady);

public record DashboardRecentAnalysisDto(
    string Id,
    string PatientName,
    string Status,
    double? NascetRight,
    double? NascetLeft,
    string? Recommendation,
    string? CompletedAt);
