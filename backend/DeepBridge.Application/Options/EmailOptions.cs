using System.ComponentModel.DataAnnotations;

namespace DeepBridge.Application.Options;

public class EmailOptions
{
    public const string SectionName = "Email";

    [Required]
    public string Host { get; set; } = "localhost";

    [Range(1, 65535)]
    public int Port { get; set; } = 1025;

    [Required]
    public string From { get; set; } = "deepbridge@deepbridge.local";

    public string? Username { get; set; }
    public string? Password { get; set; }
}
