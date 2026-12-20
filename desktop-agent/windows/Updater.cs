using System.Diagnostics;
using System.Net.Http.Json;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using Microsoft.Win32;

namespace Palverse;

/// <summary>
/// Updates the app in place. Palverse publishes /download/agent-latest.json (the deploy script writes it):
/// {"windows-x64": {"version", "file", "sha256", "size"}, "windows-arm64": {...}}. When it names a newer version,
/// the new exe is downloaded next to this one (".new"), checked against the SHA-256, and swapped in: Windows lets
/// a running exe be renamed, so this one becomes ".old", the new one takes its name (the login entry still fits),
/// starts with --updated (it waits for this copy to quit), and this copy quits. The ".old" file is removed later.
/// </summary>
sealed class Updater : IDisposable
{
    const string SettingsKey = @"Software\Palverse Agent";
    static readonly TimeSpan Every = TimeSpan.FromHours(6);
    readonly HttpClient http = new() { Timeout = TimeSpan.FromMinutes(15) };
    DateTime nextCheck = DateTime.UtcNow.AddMinutes(1);  // first check a minute after start
    bool working;

    public string? Note { get; private set; }

    record Release(string Version, string File, string Sha256, long Size);

    public static string Platform => RuntimeInformation.ProcessArchitecture == Architecture.Arm64 ? "windows-arm64" : "windows-x64";
    static string Exe => Environment.ProcessPath!;

    public static bool Enabled
    {
        get
        {
            using var key = Registry.CurrentUser.OpenSubKey(SettingsKey);
            return key?.GetValue("AutoUpdate") is not int value || value != 0;  // on unless switched off
        }
        set
        {
            using var key = Registry.CurrentUser.CreateSubKey(SettingsKey);
            key.SetValue("AutoUpdate", value ? 1 : 0, RegistryValueKind.DWord);
        }
    }

    /// <summary>Remove what an earlier update left behind (the old exe, an unfinished download).</summary>
    public static void CleanUp()
    {
        foreach (var leftover in new[] { Exe + ".old", Exe + ".new" })
        {
            try { if (File.Exists(leftover)) File.Delete(leftover); }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException) { }  // the old copy may still be exiting
        }
    }

    public bool Due => Enabled && !working && DateTime.UtcNow >= nextCheck;

    /// <summary>
    /// Look for a newer version on the server and install it. Returns true when the new copy was started and this one
    /// should quit. `current` is the running version (the core's VERSION).
    /// </summary>
    public async Task<bool> Run(string server, string current, bool manual = false, Func<bool>? idle = null)
    {
        if (working) return false;
        working = true;
        nextCheck = DateTime.UtcNow + Every;
        try
        {
            var root = new Uri(new Uri(server.TrimEnd('/') + "/"), "download/");
            if (root.Scheme != Uri.UriSchemeHttps && !root.IsLoopback) { Note = "Updates need an HTTPS server."; return false; }
            var manifest = await http.GetFromJsonAsync<Dictionary<string, Release>>(new Uri(root, "agent-latest.json"));
            if (manifest is null || !manifest.TryGetValue(Platform, out var release) ||
                !Version.TryParse(release.Version, out var latest) || !Version.TryParse(current, out var running))
            {
                Note = manual ? "No update information on the server." : Note;
                return false;
            }
            if (latest <= running)
            {
                Note = manual ? $"Palverse Agent {current} is up to date." : Note;
                return false;
            }
            if (release.File != $"palverse-agent-{Platform}.exe" || release.Size is <= 0 or > 500_000_000 ||
                release.Sha256.Length != 64)
            {
                Note = "The update information on the server is not valid.";
                return false;
            }

            Note = $"Downloading Palverse Agent {release.Version}…";
            string next = Exe + ".new";
            using (var response = await http.GetAsync(new Uri(root, release.File), HttpCompletionOption.ResponseHeadersRead))
            {
                response.EnsureSuccessStatusCode();
                await using var body = await response.Content.ReadAsStreamAsync();
                await using var file = new FileStream(next, FileMode.Create, FileAccess.Write, FileShare.None);
                await body.CopyToAsync(file);
            }
            string hash;
            await using (var file = File.OpenRead(next))
            {
                if (file.Length != release.Size) { File.Delete(next); Note = "The update download was incomplete; it will be tried again later."; return false; }
                hash = Convert.ToHexString(await SHA256.HashDataAsync(file));
            }
            if (!hash.Equals(release.Sha256, StringComparison.OrdinalIgnoreCase))
            {
                File.Delete(next);
                Note = "The update did not match its checksum and was discarded.";
                return false;
            }

            if (idle is not null && !idle())  // an action started during the download: install a little later
            {
                File.Delete(next);
                nextCheck = DateTime.UtcNow.AddMinutes(2);
                Note = $"Palverse Agent {release.Version} will install when the current action is done.";
                return false;
            }

            // Swap: this exe → .old, the new one → this name. Undo if the second step fails.
            string old = Exe + ".old";
            if (File.Exists(old)) File.Delete(old);
            File.Move(Exe, old);
            try { File.Move(next, Exe); }
            catch { File.Move(old, Exe); throw; }
            var start = new ProcessStartInfo(Exe) { UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(Exe)! };
            start.ArgumentList.Add("--background");
            start.ArgumentList.Add("--updated");
            Process.Start(start)?.Dispose();
            return true;
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or IOException or
            UnauthorizedAccessException or System.Text.Json.JsonException or NotSupportedException or System.ComponentModel.Win32Exception)
        {
            Note = $"Update failed: {ex.Message}";
            return false;
        }
        finally { working = false; }
    }

    public void Dispose() => http.Dispose();
}
