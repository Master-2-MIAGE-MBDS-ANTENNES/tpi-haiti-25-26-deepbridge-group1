using System.ComponentModel.DataAnnotations;

namespace DeepBridge.Application.Options;

public class DatasetOptions
{
    public const string SectionName = "Dataset";

    [Required]
    public string Root { get; set; } = "/data/dataset";
}
