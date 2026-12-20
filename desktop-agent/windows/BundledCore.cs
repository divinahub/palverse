using System.IO.Compression;
using System.Reflection;

namespace Palverse;

static class BundledCore
{
    public static string Prepare()
    {
        var assembly = typeof(BundledCore).Assembly;
        var root = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Palverse Agent", "Runtime");
        // The module ID changes with the embedded Python ZIP or agent source.
        var runtime = Path.Combine(root, assembly.ManifestModule.ModuleVersionId.ToString("N"));
        RemoveOthers(root, runtime);
        if (Directory.Exists(runtime)) return runtime;

        var staging = Path.Combine(root, Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(staging);
        try
        {
            using (var python = new ZipArchive(Resource(assembly, "python.zip"), ZipArchiveMode.Read))
                python.ExtractToDirectory(staging);
            using (var script = Resource(assembly, "palverse_agent.py"))
            using (var file = File.Create(Path.Combine(staging, "palverse_agent.py")))
                script.CopyTo(file);
            Directory.Move(staging, runtime);
            return runtime;
        }
        finally
        {
            if (Directory.Exists(staging)) Directory.Delete(staging, recursive: true);
        }
    }

    /// <summary>Earlier versions' runtimes (about 80 MB each) are not needed once this one runs; one in use stays.</summary>
    static void RemoveOthers(string root, string keep)
    {
        if (!Directory.Exists(root)) return;
        foreach (var dir in Directory.GetDirectories(root))
        {
            if (string.Equals(dir, keep, StringComparison.OrdinalIgnoreCase)) continue;
            try { Directory.Delete(dir, recursive: true); }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }
        }
    }

    static Stream Resource(Assembly assembly, string name) =>
        assembly.GetManifestResourceStream(name)
        ?? throw new IOException($"The executable is missing {name}. Rebuild with build_app.ps1.");
}
