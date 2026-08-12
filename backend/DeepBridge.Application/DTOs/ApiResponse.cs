namespace DeepBridge.Application.DTOs;

public record ApiError(string Field, string Message);

public record ApiMeta(int Total, int Skip, int Limit);

public class ApiResponse<T>
{
    public bool Success { get; init; }
    public int Status { get; init; }
    public string Message { get; init; } = string.Empty;
    public T? Data { get; init; }
    public IEnumerable<ApiError>? Errors { get; init; }
    public ApiMeta? Meta { get; init; }

    public static ApiResponse<T> Ok(T data, string message = "Succès") => new()
    {
        Success = true, Status = 200, Message = message, Data = data
    };

    public static ApiResponse<T> Created(T data, string message = "Créé avec succès") => new()
    {
        Success = true, Status = 201, Message = message, Data = data
    };

    public static ApiResponse<T> OkList(T data, string message, int total, int skip, int limit) => new()
    {
        Success = true, Status = 200, Message = message, Data = data,
        Meta = new ApiMeta(total, skip, limit)
    };

    public static ApiResponse<T> NotFound(string message = "Ressource non trouvée") => new()
    {
        Success = false, Status = 404, Message = message, Data = default
    };

    public static ApiResponse<T> Conflict(string message) => new()
    {
        Success = false, Status = 409, Message = message, Data = default
    };

    public static ApiResponse<T> Unauthorized(string message = "Non autorisé") => new()
    {
        Success = false, Status = 401, Message = message, Data = default
    };

    public static ApiResponse<T> ValidationError(IEnumerable<ApiError> errors) => new()
    {
        Success = false, Status = 422, Message = "Validation échouée",
        Data = default, Errors = errors
    };

    public static ApiResponse<T> ServerError(string message = "Une erreur inattendue s'est produite") => new()
    {
        Success = false, Status = 500, Message = message, Data = default
    };
}
