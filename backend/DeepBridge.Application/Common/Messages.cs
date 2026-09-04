namespace DeepBridge.Application.Common;

public static class Messages
{
    public static class Patient
    {
        public const string NotFound  = "Patient non trouvé";
        public const string Retrieved = "Patient récupéré avec succès";
        public const string Created   = "Patient créé avec succès";
        public const string Updated   = "Patient mis à jour avec succès";
        public const string Deleted   = "Patient supprimé avec succès";

        public static string MrnAlreadyExists(string mrn)  => $"Medical record number '{mrn}' already exists.";
        public static string InvalidDateFormat(string date) => $"Format de date invalide : '{date}'. Attendu yyyy-MM-dd.";
    }

    public static class Analysis
    {
        public const string NotFound  = "Analyse non trouvée";
        public const string Launched  = "Analyse lancée avec succès";
        public const string Retrieved = "Analyse récupérée avec succès";
        public const string Retried   = "Analyse relancée avec succès";
        public const string Deleted   = "Analyse supprimée avec succès";
        public const string QueueFull        = "File d'attente pleine — réessayez dans quelques instants.";
        public const string WorkerUnavailable = "Le worker ML est temporairement inaccessible — réessayez dans quelques instants.";

        public static string InvalidStatusForRetry(string status) =>
            $"Seules les analyses échouées peuvent être relancées (statut actuel : {status}).";

        public static string Timeout(double minutes) =>
            $"Analyse abandonnée après {minutes} min (timeout).";
    }
}
