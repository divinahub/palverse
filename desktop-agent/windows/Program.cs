using System.Diagnostics;
using System.Drawing.Imaging;
using System.Collections.Concurrent;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Win32;

namespace Palverse;

static class Program
{
    // WinExe has no dependable stderr. Return a short diagnostic through the
    // private temporary directory that the caller created for this capture.
    static int Capture(string path)
    {
        string stage = "initializing the display";
        try
        {
            ApplicationConfiguration.Initialize();
            var bounds = Screen.PrimaryScreen?.Bounds ?? throw new InvalidOperationException("No primary display.");
            if (bounds.Width <= 0 || bounds.Height <= 0) throw new InvalidOperationException("Empty display.");
            using var image = new Bitmap(bounds.Width, bounds.Height, PixelFormat.Format24bppRgb);
            stage = "reading the desktop";
            using (var graphics = Graphics.FromImage(image))
            {
                try { graphics.CopyFromScreen(bounds.Location, Point.Empty, bounds.Size); }
                catch (System.ComponentModel.Win32Exception ex) when (ex.NativeErrorCode != 5)
                {
                    // A display can be briefly unavailable during a resolution change.
                    System.Threading.Thread.Sleep(300);
                    graphics.CopyFromScreen(bounds.Location, Point.Empty, bounds.Size);
                }
            }
            stage = "encoding the screen";
            using var output = new MemoryStream();
            if (path.EndsWith(".jpg", StringComparison.OrdinalIgnoreCase))
            {
                var jpeg = ImageCodecInfo.GetImageEncoders().First(e => e.FormatID == ImageFormat.Jpeg.Guid);
                using var quality = new EncoderParameters(1);
                quality.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 60L);
                image.Save(output, jpeg, quality);
            }
            else image.Save(output, ImageFormat.Png);
            stage = "writing the temporary screenshot";
            using var file = File.Create(path);
            output.WriteTo(file);
            return 0;
        }
        catch (Exception ex)
        {
            var code = ex is System.ComponentModel.Win32Exception win
                ? $"Win32 {win.NativeErrorCode}" : $"{ex.GetType().Name} 0x{ex.HResult:X8}";
            var tip = stage switch {
                "reading the desktop" or "initializing the display" =>
                    "Unlock the desktop and check for a secure prompt. If using RDP, reconnect to the same session and keep it visible.",
                "writing the temporary screenshot" => "Check free space and write access to the Windows temporary folder.",
                _ => "Try a lower display resolution and restart Palverse Agent."
            };
            try { File.WriteAllText(path + ".error", $"Screen capture failed while {stage} ({code}). {tip}"); }
            catch (Exception) { return 3; }
            return 2;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        if (args is ["--capture", var path]) return Capture(path);
        ApplicationConfiguration.Initialize();
        if (args is ["--overlay-preview", var folder])
        {
            // The overlay's pieces as PNG files (at 100% and 150% scale), to check its look without an agent at work.
            Directory.CreateDirectory(folder);
            foreach (int dpi in new[] { 96, 144 })
            {
                foreach (bool hover in new[] { false, true })
                    using (var bar = ControlOverlay.PaintBar(dpi / 96f, hover, out _))
                        bar.Save(Path.Combine(folder, $"bar{(hover ? "-hover" : "")}-{dpi}.png"), ImageFormat.Png);
                foreach (bool active in new[] { false, true })
                    using (var arrow = ControlOverlay.PaintCursor(ControlOverlay.CursorUnit(dpi), active, out _))
                        arrow.Save(Path.Combine(folder, $"cursor-{(active ? "active" : "idle")}-{dpi}.png"), ImageFormat.Png);
            }
            return 0;
        }
        if (args is ["--overlay-demo"])
        {
            // The overlay at work in the foreground window, without the core: a click every 3 s at four places, for 16 s.
            ControlOverlay.Capturable = true;
            using var overlay = new ControlOverlay();
            overlay.StopRequested += () => Console.WriteLine("Stop pressed");
            var screen = Screen.PrimaryScreen!.Bounds;
            double[][] spots = [[0.3, 0.45], [0.6, 0.35], [0.75, 0.65], [0.45, 0.75]];
            int step = 0;
            using var clicks = new System.Windows.Forms.Timer { Interval = 3000 };
            clicks.Tick += (_, _) =>
            {
                if (step == spots.Length) { clicks.Stop(); return; }
                var s = spots[step++];
                overlay.Update($"{{\"scope\":\"foreground\",\"point\":[{(int)(screen.Left + screen.Width * s[0])},{(int)(screen.Top + screen.Height * s[1])}]}}");
            };
            clicks.Start();
            using var end = new System.Windows.Forms.Timer { Interval = 16000 };
            end.Tick += (_, _) => Application.ExitThread();
            end.Start();
            Application.Run();
            return 0;
        }
        if (args is ["--ask", var text, var minutes, var timeout])
            return Ask(text, minutes, int.Parse(timeout));

        bool updated = args.Contains("--updated");
        using var mutex = new Mutex(true, @"Local\PalverseAgent.Tray", out bool first);
        // Interactive duplicates are resolved by the worker's server-specific lock.
        if (!first && !updated && args.Contains("--background")) return 0;
        if (!first && updated)
        {
            // Started by the previous version's updater: wait for it to quit, then take over.
            try { if (!mutex.WaitOne(TimeSpan.FromSeconds(60))) return 0; }
            catch (AbandonedMutexException) { }
        }
        Updater.CleanUp();
        using var app = new TrayApp(updated);
        if (!args.Contains("--background")) app.ShowSettings();
        app.Start();
        Application.Run(app);
        return 0;
    }

    static int Ask(string text, string minutes, int seconds)
    {
        using var dialog = new Form
        {
            Text = "Palverse Agent", Width = 570, Height = 410, MinimumSize = new Size(480, 320),
            StartPosition = FormStartPosition.CenterScreen, TopMost = true, MaximizeBox = false
        };
        var buttons = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 55, Padding = new Padding(12) };
        var deny = new Button { Text = "Deny", DialogResult = DialogResult.Cancel, AutoSize = true };
        buttons.Controls.Add(deny);
        buttons.Controls.Add(new Button { Text = "Allow once", DialogResult = DialogResult.Yes, AutoSize = true });
        buttons.Controls.Add(new Button { Text = $"Allow {minutes} min", DialogResult = DialogResult.OK, AutoSize = true });
        dialog.Controls.Add(new TextBox
        {
            Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical,
            Text = text.Replace("\n", Environment.NewLine), Font = SystemFonts.MessageBoxFont, TabStop = false
        });
        dialog.Controls.Add(buttons);
        dialog.AcceptButton = dialog.CancelButton = deny;
        using var timer = new System.Windows.Forms.Timer { Interval = seconds * 1000 };
        timer.Tick += (_, _) => dialog.DialogResult = DialogResult.Cancel;
        timer.Start();
        return dialog.ShowDialog() switch { DialogResult.Yes => 10, DialogResult.OK => 11, _ => 0 };
    }
}

record LogEntry(double T, string? Who, string? What, string? Status, string? Error);
record LocalBrain(string Id, string Name);
record AgentState(string Version, bool Paired, string? Name, string Status, string? Error, bool Paused,
    string Mode, [property: JsonPropertyName("session_min")] int SessionMinutes, string[] Folders,
    Dictionary<string, int> Sessions, LogEntry[] Log, string? Server = null, bool Busy = false,
    [property: JsonPropertyName("local_chrome")] bool LocalChrome = false,
    [property: JsonPropertyName("local_brains")] LocalBrain[]? LocalBrains = null,
    [property: JsonPropertyName("brain_login")] string? BrainLogin = null,
    Diagnosis? Diagnosis = null, string? Proxy = null, bool Notify = true);
// Why the agent cannot reach Palverse (palverse_agent.py diagnose): shown in Settings with what fixes each problem.
record Issue(string Id, string Level, string Title, string Detail, string Fix, string? Action, bool It, IssueCert? Cert = null);
// The certificate the network shows for a Palverse host (trust_cert / untrust_cert): who issued it and its SHA-256 fingerprint.
record IssueCert(string Host, string Sha256, string? Issuer, string? Subject, string? Expires);
record Diagnosis(double Checked, string? Proxy, Issue[] Issues, [property: JsonPropertyName("it_message")] string? ItMessage);

sealed class TrayApp : ApplicationContext
{
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string Name = "Palverse Agent";
    static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);
    readonly ConcurrentDictionary<string, TaskCompletionSource<JsonElement>> requests = new();
    readonly System.Windows.Forms.Timer timer = new() { Interval = 2000 };
    readonly Icon icon = Icon.ExtractAssociatedIcon(Environment.ProcessPath!) ?? SystemIcons.Application;
    readonly NotifyIcon tray;
    readonly ContextMenuStrip menu = new();
    readonly ToolStripMenuItem status = new("Starting…") { Enabled = false };
    readonly ToolStripMenuItem pause = new("Pause") { Enabled = false };
    readonly SettingsWindow settings;
    readonly Control overlayDispatcher = new();
    readonly ControlOverlay overlay = new();
    readonly Updater updater = new();
    readonly bool updated;
    Process? core;
    DateTime retryAt;
    AgentState? state;
    double? lastAction;
    bool refreshing, acting, quitting;
    string? launchError;
    volatile string? coreError;
    string? requestError;

    // A failed request: {"error": "..."} without the status's "version". A status's own "error" (null or text) is not one.
    static string? CoreError(JsonElement response) =>
        response.ValueKind != JsonValueKind.Object || response.TryGetProperty("version", out _) ? null
        : response.TryGetProperty("error", out var e) && e.ValueKind == JsonValueKind.String && e.GetString() is { Length: > 0 } text ? text
        : null;

    static void Log(string line)
    {
        try { File.AppendAllText(CoreLog, $"{DateTime.Now:s} {line}{Environment.NewLine}"); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
    static readonly string CoreLog = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Palverse Agent", "agent.log");

    public TrayApp(bool updated = false)
    {
        this.updated = updated;
        _ = overlayDispatcher.Handle;
        settings = new SettingsWindow(this, icon);
        tray = new NotifyIcon { Icon = icon, Text = Name, Visible = true, ContextMenuStrip = menu };
        menu.Items.Add(status);
        menu.Items.Add(pause);
        var transfer = menu.Items.Add("Move desktop to console and disconnect RDP", null, async (_, _) =>
        {
            ShowSettings();
            await settings.TransferDesktop();
        });
        menu.Opening += (_, _) =>
        {
            transfer.Visible = state?.Paired == true && settings.OfferHandoff;
            transfer.Enabled = settings.CanHandoff;
        };
        menu.Items.Add("Settings…", null, (_, _) => ShowSettings());
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Quit Palverse Agent", null, (_, _) => ExitThread());
        pause.Click += async (_, _) => await Act(new { action = state?.Paused == true ? "resume" : "pause" });
        tray.DoubleClick += (_, _) => ShowSettings();
        overlay.StopRequested += () => _ = StopAgents();
        timer.Tick += async (_, _) => await Refresh();
    }

    public void ShowSettings()
    {
        settings.Show();
        if (settings.WindowState == FormWindowState.Minimized) settings.WindowState = FormWindowState.Normal;
        settings.Activate();
    }

    public void Start()
    {
        KeepLoginPath();
        timer.Start();
    }

    // "Open at login" stores this exe's path: when the exe was moved or re-downloaded elsewhere, point the entry here.
    void KeepLoginPath()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey, writable: true);
            if (key?.GetValue(Name) is string current && current != LoginCommand) key.SetValue(Name, LoginCommand);
        }
        catch (Exception ex) when (ex is UnauthorizedAccessException or IOException or System.Security.SecurityException) { }
    }

    string? warnedDuplicate;

    void LaunchCore()
    {
        if (core is { HasExited: true, ExitCode: 73 }) { ExitThread(); return; }
        if (core is { HasExited: false } || DateTime.UtcNow < retryAt) return;
        core?.Dispose();
        core = null;
        retryAt = DateTime.UtcNow.AddSeconds(30);
        try
        {
            string runtime = BundledCore.Prepare();
            var start = new ProcessStartInfo(Path.Combine(runtime, "python.exe"))
            {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = runtime,
                RedirectStandardInput = true, StandardInputEncoding = new UTF8Encoding(false),
                RedirectStandardOutput = true, StandardOutputEncoding = Encoding.UTF8,
                RedirectStandardError = true, StandardErrorEncoding = Encoding.UTF8
            };
            start.ArgumentList.Add("-X");
            start.ArgumentList.Add("utf8");
            start.ArgumentList.Add(Path.Combine(runtime, "palverse_agent.py"));
            start.ArgumentList.Add("run");
            start.ArgumentList.Add("--no-open");
            start.Environment["PALVERSE_NATIVE"] = "1";
            start.Environment["PALVERSE_AGENT_APP"] = Environment.ProcessPath!;
            start.Environment["PALVERSE_PARENT_PID"] = Environment.ProcessId.ToString();
            string channel = $"palverse-overlay-{Guid.NewGuid():N}:";
            start.Environment["PALVERSE_OVERLAY_CHANNEL"] = channel;
            string ipc = $"palverse-ipc-{Guid.NewGuid():N}:";
            start.Environment["PALVERSE_IPC_CHANNEL"] = ipc;
            if (SystemProxy() is string proxy) start.Environment["PALVERSE_SYSTEM_PROXY"] = proxy;
            var process = Process.Start(start)!;
            core = process;
            process.OutputDataReceived += (_, e) =>
            {
                if (e.Data is not { } line) return;
                if (line.StartsWith(ipc, StringComparison.Ordinal))
                {
                    using var reply = JsonDocument.Parse(line[ipc.Length..]);
                    var id = reply.RootElement.GetProperty("id").GetString()!;
                    if (requests.TryRemove(id, out var request))
                        request.TrySetResult(reply.RootElement.GetProperty("data").Clone());
                    return;
                }
                if (!line.StartsWith(channel, StringComparison.Ordinal)) return;
                try
                {
                    overlayDispatcher.BeginInvoke(() =>
                    {
                        if (!quitting && core == process && !process.HasExited)
                            overlay.Update(line[channel.Length..]);
                    });
                }
                catch (InvalidOperationException) { } // The tray closed while draining output.
            };
            // The core's errors (a Python traceback, "already running") go to agent.log and the last one to Settings,
            // so a core that stops or never answers says why instead of only "Starting…".
            process.ErrorDataReceived += (_, e) =>
            {
                if (string.IsNullOrWhiteSpace(e.Data)) return;
                coreError = e.Data.Trim();
                Log(e.Data);
            };
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            launchError = null;
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        {
            launchError = $"Could not start the bundled agent. {ex.Message}";
        }
    }

    async Task<JsonElement> Send(object? action = null)
    {
        if (core is not { HasExited: false } process) throw new IOException("The bundled agent is starting.");
        string id = Guid.NewGuid().ToString("N");
        var request = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        requests[id] = request;
        try
        {
            process.StandardInput.WriteLine(JsonSerializer.Serialize(new { id, action }));
            return await request.Task.WaitAsync(TimeSpan.FromSeconds(45));
        }
        finally { requests.TryRemove(id, out _); }
    }

    async Task Refresh()
    {
        if (refreshing || acting || quitting) return;
        refreshing = true;
        try
        {
            try
            {
                LaunchCore();
                if (quitting) return;
                var response = await Send();
                if (response.TryGetProperty("duplicate", out var duplicate))
                {
                    string server = duplicate.GetString() ?? "";
                    string target = response.GetProperty("target").GetString() ?? "";
                    if (warnedDuplicate != server + "|" + target)
                    {
                        warnedDuplicate = server + "|" + target;
                        string message = $"An agent is already running on this PC for {server}.";
                        if (target.Length == 0)
                            MessageBox.Show(message + " Stop it from its original app or account first.", Name);
                        else if (MessageBox.Show(message + "\n\nStop it and take over? Active work may be interrupted.",
                            Name, MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes)
                        {
                            await Act(new { action = "takeover", server, target });
                            return;
                        }
                        ExitThread();
                        return;
                    }
                }
                else warnedDuplicate = null;
                // The status always carries "error" (null, or the connection problem while offline): only an answer
                // without "version" is a failed request (0.8.6-0.8.8 treated every status as failed: stuck on Starting…).
                requestError = CoreError(response);
                state = requestError == null ? response.Deserialize<AgentState>(JsonOptions) : null;
            }
            catch (JsonException ex)
            {
                state = null;
                requestError = $"Could not read the agent's answer: {ex.Message}";
                Log(requestError);
            }
            catch (Exception ex) when (ex is IOException or InvalidOperationException or TimeoutException)
            {
                state = null;
                LaunchCore();
            }
            if (quitting) return;
            status.Text = state is null ? (core is { HasExited: true } ? "Core stopped" : "Starting…")
                : !state.Paired ? "Not paired" : state.Paused ? "Paused" : state.Status;
            tray.Text = $"{Name} · {status.Text}";
            pause.Enabled = state?.Paired == true;
            pause.Text = state?.Paused == true ? "Resume" : "Pause";
            settings.Render(state, status.Text, launchError ?? (core is { HasExited: true } p
                ? $"The Python core exited ({p.ExitCode}). {coreError} (log: {CoreLog})"
                : state == null && (requestError ?? coreError) is string problem ? $"The agent core reports: {problem} (log: {CoreLog})" : null));
            if (state is { Log.Length: > 0 } current)
            {
                var latest = current.Log[0];
                if (lastAction is double previous && latest.T > previous && current.Mode == "auto" && current.Notify)  // Settings → Show notifications
                    tray.ShowBalloonTip(5000, latest.Who ?? Name, latest.What ?? latest.Status ?? "", ToolTipIcon.Info);
                lastAction = latest.T;
            }
            else if (state != null) lastAction = 0;
            if (updated && state != null && !announced)
            {
                announced = true;
                tray.ShowBalloonTip(5000, Name, $"Updated to version {state.Version}.", ToolTipIcon.Info);
            }
            // Update only while idle: no action running and no "Allow N min" session to cut short.
            if (updater.Due && state is { Busy: false, Sessions.Count: 0 }) _ = Update(state, manual: false);
        }
        finally { refreshing = false; }
    }

    bool announced;

    public string? UpdateNote => updater.Note;

    public Task CheckForUpdates() => state is null ? Task.CompletedTask : Update(state, manual: true);

    async Task Update(AgentState current, bool manual)
    {
        if (await updater.Run(current.Server ?? "https://palverse.io", current.Version, manual,
                idle: () => state is { Busy: false, Sessions.Count: 0 } && !acting)) ExitThread();
        else if (manual) settings.Note(updater.Note ?? "");
    }

    // Stop on the overlay: not queued behind another request (Act drops a second one while the first runs).
    async Task StopAgents()
    {
        try
        {
            var response = await Send(new { action = "stop" });
            if (CoreError(response) is string error) throw new IOException(error);
            tray.ShowBalloonTip(4000, Name, "Stopped. Agents must ask again before they use this computer.", ToolTipIcon.Info);
        }
        catch (Exception ex) when (ex is IOException or InvalidOperationException or JsonException or TimeoutException)
        {
            tray.ShowBalloonTip(4000, Name, "Could not reach the local agent to stop it. Pause it from this icon.", ToolTipIcon.Warning);
        }
        await Refresh();
    }

    // "Trust my company's certificate" while pairing: the certificate this network shows for Palverse (cert_preview).
    // Ok false = the core could not read it (its reason is shown); Cert null = nothing to trust.
    public async Task<(bool Ok, IssueCert? Cert)> PreviewCertificate()
    {
        try
        {
            var response = await Send(new { action = "cert_preview" });
            if (CoreError(response) is string error) { settings.Note(error); return (false, null); }
            if (response.TryGetProperty("note", out var note)) settings.Note(note.GetString() ?? "");
            return (true, response.TryGetProperty("cert", out var cert) && cert.ValueKind == JsonValueKind.Object
                ? cert.Deserialize<IssueCert>(JsonOptions) : null);
        }
        catch (Exception ex) when (ex is IOException or InvalidOperationException or JsonException or TimeoutException)
        {
            settings.Note("The local agent did not complete the request.");
            return (false, null);
        }
    }

    public async Task Act(object action)
    {
        if (acting || quitting) return;
        acting = true;
        settings.Note("Working…");
        try
        {
            var response = await Send(action);
            settings.Note(response.TryGetProperty("note", out var note) ? note.GetString() ?? ""
                : CoreError(response) ?? "No response from the agent.");
        }
        catch (Exception ex) when (ex is IOException or InvalidOperationException or JsonException or TimeoutException)
        {
            if (!quitting) settings.Note("The local agent did not complete the request.");
        }
        finally { acting = false; }
        await Refresh();
    }

    // The proxy Windows uses for palverse.io, including PAC scripts and WPAD, which the agent's Python cannot read.
    static string? SystemProxy()
    {
        try
        {
            var target = new Uri("https://palverse.io/");
            var proxy = System.Net.Http.HttpClient.DefaultProxy.GetProxy(target);
            return proxy == null || proxy == target || proxy.Host == target.Host ? null : proxy.GetLeftPart(UriPartial.Authority);
        }
        catch (Exception ex) when (ex is InvalidOperationException or System.Net.WebException or UriFormatException) { return null; }
    }

    // Fix it (Settings → Connection): allow this app and its bundled Python through Windows Firewall (outgoing HTTPS only),
    // add Defender exclusions, and remove the download block. Windows asks for an administrator once.
    public async Task FixNetwork()
    {
        string exe = Environment.ProcessPath!;
        string runtime = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Palverse Agent");
        static string Quote(string value) => "'" + value.Replace("'", "''") + "'";
        string script = string.Join("\n",
            "$ErrorActionPreference = 'Continue'",
            $"$exe = {Quote(exe)}; $runtime = {Quote(runtime)}",
            "Unblock-File -LiteralPath $exe -ErrorAction SilentlyContinue",
            "Get-NetFirewallRule -DisplayName 'Palverse Agent*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule",
            "$programs = @($exe) + @(Get-ChildItem -LiteralPath (Join-Path $runtime 'Runtime') -Recurse -Include python.exe,pythonw.exe -ErrorAction SilentlyContinue | ForEach-Object FullName)",
            "foreach ($p in $programs) { New-NetFirewallRule -DisplayName ('Palverse Agent - ' + $p) -Direction Outbound -Program $p -Protocol TCP -RemotePort 443 -Action Allow -Profile Any | Out-Null }",
            "if (Get-Command Add-MpPreference -ErrorAction SilentlyContinue) { Add-MpPreference -ExclusionPath $exe, $runtime -ErrorAction SilentlyContinue }");
        var start = new ProcessStartInfo("powershell.exe")
        {
            UseShellExecute = true, Verb = "runas", WindowStyle = ProcessWindowStyle.Hidden,
            Arguments = "-NoProfile -ExecutionPolicy Bypass -EncodedCommand " + Convert.ToBase64String(Encoding.Unicode.GetBytes(script))
        };
        try
        {
            using var process = Process.Start(start)!;
            await process.WaitForExitAsync();
            settings.Note(process.ExitCode == 0 ? "Allowed Palverse Agent in Windows Firewall and Defender. Checking again…"
                : $"The fix stopped with code {process.ExitCode}; your company may manage these settings. Use Copy message for IT.");
        }
        catch (System.ComponentModel.Win32Exception ex) when (ex.NativeErrorCode == 1223)
        {
            settings.Note("Cancelled: Windows needs an administrator to allow Palverse Agent.");
            return;
        }
        await Act(new { action = "diagnose" });
    }

    public bool AtLogin
    {
        get
        {
            using var key = Registry.CurrentUser.OpenSubKey(RunKey);
            return key?.GetValue(Name) as string == LoginCommand;
        }
    }

    static string LoginCommand => $"\"{Environment.ProcessPath}\" --background";

    public void SetAtLogin(bool enabled)
    {
        using var key = Registry.CurrentUser.CreateSubKey(RunKey);
        if (enabled) key.SetValue(Name, LoginCommand);
        else key.DeleteValue(Name, false);
    }

    protected override void ExitThreadCore()
    {
        quitting = true;
        timer.Stop();
        overlay.Clear();
        tray.Visible = false;
        if (core is { HasExited: false })
        {
            try { core.Kill(entireProcessTree: true); }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
        }
        base.ExitThreadCore();
    }

    protected override void Dispose(bool disposing)
    {
        if (disposing)
        {
            tray.Dispose();
            menu.Dispose();
            timer.Dispose();
            overlayDispatcher.Dispose();
            overlay.Dispose();
            settings.Dispose();
            icon.Dispose();
            core?.Dispose();
            updater.Dispose();
        }
        base.Dispose(disposing);
    }
}
