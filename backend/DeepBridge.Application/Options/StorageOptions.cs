using System.ComponentModel.DataAnnotations;

namespace DeepBridge.Application.Options;

public class StorageOptions
{
    public const string SectionName = "Storage";

    [Required]
    public string DicomBasePath { get; set; } = "uploads/dicom";

    [Required]
    public string OutputsBasePath { get; set; } = "/data/outputs";

    [Required]
    public string BackupsBasePath { get; set; } = "/data/backups";

    public long MaxUploadFileSizeBytes { get; set; } = 200L * 1024 * 1024; // 200 MB par fichier
    public int  MaxFilesPerPatient     { get; set; } = 5_000;
}
