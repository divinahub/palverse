namespace Palverse;

sealed class SettingsWindow : Form
{
    readonly TrayApp app;
    readonly Button handoff;
    readonly CheckBox unattended = new() { Text = "Enable Unattended VPS", AutoSize = true };
    public bool OfferHandoff => unattended.Checked && SystemInformation.TerminalServerSession && !VpsDesktop.OnConsole;
    public bool CanHandoff => OfferHandoff && handoff.Enabled && !moving;
    readonly Label vpsState = new() { AutoSize = true, MaximumSize = new Size(545, 0) };
    bool moving;
    readonly Label status = new() { AutoSize = true, MaximumSize = new Size(575, 0) };
    readonly Label note = new() { AutoSize = true, MaximumSize = new Size(575, 0) };
    readonly TextBox code = new() { Width = 135, PlaceholderText = "Pairing code", CharacterCasing = CharacterCasing.Upper };
    readonly TextBox name = new() { Width = 200, PlaceholderText = "Computer name (optional)" };
    readonly FlowLayoutPanel pairing, paired, connection, issues = new() { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false };
    readonly TextBox proxy = new() { Width = 380, PlaceholderText = "Proxy, if the network needs one: http://host:port" };
    string? shownDiagnosis;
    Diagnosis? diagnosis;
    readonly ComboBox mode = new() { Width = 210, DropDownStyle = ComboBoxStyle.DropDownList };
    readonly NumericUpDown minutes = new() { Minimum = 1, Maximum = 480, Width = 65 };
    readonly ListBox folders = new() { Width = 560, Height = 85, HorizontalScrollbar = true };
    readonly ListBox log = new() { Width = 560, Height = 135, HorizontalScrollbar = true };
    readonly Button remove, askAgain, pause;
    readonly Label sessions = new() { AutoSize = true, MaximumSize = new Size(540, 0) };
    readonly CheckBox trustCompany = new()
    {
        Text = "My company inspects HTTPS traffic: trust its certificate (shows it first)", AutoSize = true, Margin = new Padding(3, 6, 3, 0)
    };
    readonly CheckBox login = new() { Text = "Open Palverse Agent at login", AutoSize = true };
    readonly CheckBox autoUpdate = new() { Text = "Update automatically", AutoSize = true, Margin = new Padding(3, 7, 3, 0) };
    readonly CheckBox notifications = new() { Text = "Show notifications of what agents do", AutoSize = true, Margin = new Padding(3, 6, 3, 0) };
    readonly FlowLayoutPanel content;
    readonly List<Label> wrapping = [];  // long texts: wrapped at the window's width (Fit)
    readonly Label updateNote = new() { AutoSize = true, MaximumSize = new Size(575, 0) };
    readonly CheckBox chrome = new() { Text = "Enable Remote Chrome", AutoSize = true };
    readonly ComboBox provider = new() { Width = 140, DropDownStyle = ComboBoxStyle.DropDownList };
    readonly TextBox brainName = new() { Width = 170, PlaceholderText = "Brain name (optional)" };
    readonly ListBox brains = new() { Width = 560, Height = 65, DisplayMember = "Name" };
    readonly TextBox brainLogin = new() { Width = 560, Height = 75, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Visible = false };
    bool rendering;

    public SettingsWindow(TrayApp app, Icon icon)
    {
        this.app = app;
        Text = "Palverse Agent";
        Icon = icon;
        // Sizes below are at 96 DPI (100%). Saying so lets Windows scale every control with the text at 125-200% and on each
        // monitor (PerMonitorV2); without AutoScaleDimensions only the text grew and the controls stayed small (0.9.7, Windows 11).
        AutoScaleDimensions = new SizeF(96F, 96F);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(625, 660);
        MinimumSize = new Size(645, 470);
        StartPosition = FormStartPosition.CenterScreen;

        content = new FlowLayoutPanel
        {
            Dock = DockStyle.Fill, AutoScroll = true, FlowDirection = FlowDirection.TopDown,
            WrapContents = false, Padding = new Padding(18)
        };
        Controls.Add(content);
        content.Controls.Add(status);
        // Connection: why Palverse cannot be reached and what fixes it (the core's diagnosis); hidden while all is well
        connection = Section(content, "Connection");
        connection.Controls.Add(issues);
        Row(connection, proxy, Button("Save proxy", () => app.Act(new { action = "proxy", proxy = proxy.Text.Trim() })));
        Row(connection, Button("Check again", () => app.Act(new { action = "diagnose" })), Button("Copy message for IT", CopyForIT));
        connection.Visible = false;
        pairing = Section(content, "Pair this computer");
        pairing.Controls.Add(new Label
        {
            AutoSize = true, MaximumSize = new Size(560, 0),
            Text = "In Palverse, open Agent Settings → Capabilities → Computers → Add a computer."
        });
        Row(pairing, code, name, Button("Pair", async () =>
        {
            string pairCode = code.Text.Trim(), pairName = name.Text.Trim();
            if (trustCompany.Checked && !await TrustBeforePairing()) return;
            await app.Act(new { action = "pair", code = pairCode, name = pairName });
        }));
        pairing.Controls.Add(trustCompany);

        paired = Section(content, "Computer access");
        pause = Button("Pause", () => app.Act(new { action = paused ? "resume" : "pause" }));
        mode.Items.AddRange(["Ask before acting", "Allow automatically"]);
        mode.SelectionChangeCommitted += async (_, _) =>
            await app.Act(new { action = "mode", mode = mode.SelectedIndex == 1 ? "auto" : "ask" });
        Row(paired, pause, mode);
        notifications.CheckedChanged += async (_, _) =>
        {
            if (!rendering) await app.Act(new { action = "notifications", enabled = notifications.Checked });
        };
        paired.Controls.Add(notifications);
        Row(paired, new Label { Text = "Allow session for", AutoSize = true, Margin = new Padding(3, 8, 3, 0) },
            minutes, new Label { Text = "minutes", AutoSize = true, Margin = new Padding(3, 8, 3, 0) },
            Button("Save", () => app.Act(new { action = "session", minutes = (int)minutes.Value })));
        askAgain = Button("Ask again", () => app.Act(new { action = "stop_sessions" }));
        Row(paired, askAgain, sessions);
        paired.Controls.Add(new Label { AutoSize = true, Text = "Move the mouse to the top-left of the primary display to end an active session." });

        handoff = Button("Move desktop to console and disconnect RDP", TransferDesktop);
        unattended.Checked = VpsDesktop.Enabled;
        unattended.CheckedChanged += (_, _) =>
        {
            if (rendering) return;
            try { VpsDesktop.Enabled = unattended.Checked; }
            catch (Exception ex) when (ex is UnauthorizedAccessException or IOException or System.Security.SecurityException)
            {
                rendering = true;
                unattended.Checked = VpsDesktop.Enabled;
                rendering = false;
                Note($"Could not save the VPS setting. {ex.Message}");
            }
            handoff.Visible = OfferHandoff;
            vpsState.Visible = unattended.Checked;
        };
        paired.Controls.Add(unattended);
        paired.Controls.Add(vpsState);
        paired.Controls.Add(handoff);

        paired.Controls.Add(Heading("Local execution"));
        chrome.CheckedChanged += async (_, _) =>
        {
            if (!rendering) await app.Act(new { action = "local_chrome", enabled = chrome.Checked });
        };
        paired.Controls.Add(chrome);
        provider.Items.AddRange(["Codex", "Claude Code"]);
        provider.SelectedIndex = 0;
        Row(paired, provider, brainName, Button("Add Brain", () => app.Act(new
        {
            action = "local_brain_add", type = provider.SelectedIndex == 0 ? "codex" : "claude_code", name = brainName.Text
        })));
        paired.Controls.Add(brains);
        var signIn = Button("Sign in", () => brains.SelectedItem is LocalBrain brain
            ? app.Act(new { action = "local_brain_login", id = brain.Id }) : Task.CompletedTask);
        var removeBrain = Button("Remove", () => brains.SelectedItem is LocalBrain brain
            ? app.Act(new { action = "local_brain_remove", id = brain.Id }) : Task.CompletedTask);
        signIn.Enabled = removeBrain.Enabled = false;
        brains.SelectedIndexChanged += (_, _) => signIn.Enabled = removeBrain.Enabled = brains.SelectedIndex >= 0;
        Row(paired, signIn, removeBrain);
        paired.Controls.Add(brainLogin);
        paired.Controls.Add(Heading("Folders agents may read and write"));
        paired.Controls.Add(folders);
        remove = Button("Remove", () => folders.SelectedItem is string path
            ? app.Act(new { action = "remove_folder", path }) : Task.CompletedTask);
        folders.SelectedIndexChanged += (_, _) => remove.Enabled = folders.Items.Count > 1 && folders.SelectedIndex >= 0;
        Row(paired, Button("Add a folder…", AddFolder), remove);

        paired.Controls.Add(Heading("Recent actions"));
        paired.Controls.Add(log);
        paired.Controls.Add(Button("Unpair", async () =>
        {
            if (MessageBox.Show(this, "Forget the pairing on this PC? You can also remove the computer in Palverse.",
                Text, MessageBoxButtons.YesNo, MessageBoxIcon.Question, MessageBoxDefaultButton.Button2) == DialogResult.Yes)
                await app.Act(new { action = "unpair" });
        }));
        login.CheckedChanged += (_, _) =>
        {
            if (rendering) return;
            try { app.SetAtLogin(login.Checked); }
            catch (Exception ex) when (ex is UnauthorizedAccessException or IOException or System.Security.SecurityException)
            { Note($"Could not change startup settings. {ex.Message}"); }
        };
        content.Controls.Add(login);
        autoUpdate.Checked = Updater.Enabled;
        autoUpdate.CheckedChanged += (_, _) =>
        {
            if (rendering) return;
            try { Updater.Enabled = autoUpdate.Checked; }
            catch (Exception ex) when (ex is UnauthorizedAccessException or IOException or System.Security.SecurityException)
            { Note($"Could not change the update setting. {ex.Message}"); }
        };
        // On their own rows: one row was cut off on the right at 125-150% display scaling.
        content.Controls.Add(autoUpdate);
        Row(content, Button("Check for updates", () => app.CheckForUpdates()),
            Button("Check connection", () => app.Act(new { action = "diagnose" })));
        content.Controls.Add(updateNote);
        content.Controls.Add(note);
        pairing.Visible = paired.Visible = false;
        wrapping.AddRange([status, note, vpsState, sessions, updateNote]);
        content.Resize += (_, _) => Fit();
        Shown += (_, _) => Fit();
        DpiChanged += (_, _) => BeginInvoke(new Action(Fit));  // another monitor: sizes follow the new text size
        VisibleChanged += (_, _) => { if (Visible) Fit(); };
        FontChanged += (_, _) => Fit();
        FormClosing += (_, e) =>
        {
            if (e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); }
        };
    }

    bool paused;
    int? savedMinutes;

    public async Task TransferDesktop()
    {
        if (!CanHandoff || paused || mode.SelectedIndex != 1) return;
        moving = true;
        handoff.Enabled = false;
        try { await VpsDesktop.Transfer(this); }
        finally { moving = false; }
    }

    public void Render(AgentState? state, string currentStatus, string? error)
    {
        rendering = true;
        try
        {
            status.Text = state == null ? currentStatus : $"{state.Name ?? "This PC"} · {currentStatus} · v{state.Version}";
            status.Text += (error ?? state?.Error) is string detail ? Environment.NewLine + detail : "";
            ShowDiagnosis(state);
            pairing.Visible = state is { Paired: false };
            paired.Visible = state is { Paired: true };
            login.Checked = app.AtLogin;
            updateNote.Text = app.UpdateNote ?? "";
            if (state is not { Paired: true }) return;
            code.Clear();
            name.Clear();
            chrome.Checked = state.LocalChrome;
            notifications.Checked = state.Notify;
            var registered = state.LocalBrains ?? [];
            if (!brains.Items.Cast<LocalBrain>().SequenceEqual(registered))
            {
                var selected = brains.SelectedItem as LocalBrain;
                brains.Items.Clear();
                brains.Items.AddRange(registered);
                if (selected != null) brains.SelectedItem = selected;
            }
            string loginOutput = state.BrainLogin ?? "";
            if (brainLogin.Text != loginOutput) brainLogin.Text = loginOutput;
            brainLogin.Visible = loginOutput.Length > 0;
            paused = state.Paused;
            pause.Text = paused ? "Resume" : "Pause";
            mode.SelectedIndex = state.Mode == "auto" ? 1 : 0;
            bool console = VpsDesktop.OnConsole;
            bool rdp = !console && SystemInformation.TerminalServerSession;
            handoff.Visible = unattended.Checked && rdp;
            vpsState.Visible = unattended.Checked;
            handoff.Enabled = rdp && !paused && !moving && state.Mode == "auto" && !state.Busy && state.Status == "online";
            vpsState.Text = console ? "Console session. Keep Windows signed in and unlocked. No RDP client is needed."
                : !rdp ? "No active console. Reconnect through Remote Desktop or your provider's console."
                : paused || state.Mode != "auto" ? "Resume the agent and select Allow automatically for unattended access."
                : state.Busy || state.Status != "online" ? "Wait for the agent to be online and idle before disconnecting."
                : "Use this button instead of closing RDP. Windows will leave the console unlocked until it locks, signs out or restarts.";
            if (savedMinutes != state.SessionMinutes)
            {
                minutes.Value = Math.Clamp(state.SessionMinutes, 1, 480);
                savedMinutes = state.SessionMinutes;
            }
            sessions.Text = string.Join(", ", state.Sessions.Select(pair => $"{pair.Key} ({(pair.Value + 59) / 60} min)"));
            askAgain.Enabled = state.Sessions.Count > 0;
            Replace(folders, state.Folders);
            remove.Enabled = folders.Items.Count > 1 && folders.SelectedIndex >= 0;
            Replace(log, state.Log.Take(20).Select(x =>
                $"{DateTimeOffset.FromUnixTimeSeconds((long)x.T).ToLocalTime():t}  {x.Who} · {x.What} · {x.Status} {x.Error}"));
        }
        finally { rendering = false; }
    }

    public void Note(string message) => note.Text = message;

    // Sizes come from the text as drawn on this monitor (its font), not from fixed pixels: Windows 11 enlarged the text but
    // not the boxes at 150-200% and per monitor (0.9.7-0.9.9: "Allow autom…", a tiny minutes box, one-line lists).
    // Lists and long texts take the window's width (up to a readable one), so nothing is cut off or squeezed.
    int Em(Control c, double chars) => (int)Math.Ceiling(TextRenderer.MeasureText("abcdefghijklmnopqrstuvwxyz", c.Font).Width / 26.0 * chars);
    static int TextWidth(Control c, IEnumerable<string> texts) => texts.Select(t => TextRenderer.MeasureText(t, c.Font).Width).DefaultIfEmpty(0).Max();

    void Fit()
    {
        int room = content.ClientSize.Width - content.Padding.Horizontal - SystemInformation.VerticalScrollBarWidth - LogicalToDeviceUnits(12);
        if (room < LogicalToDeviceUnits(300)) return;
        int width = Math.Min(room, Em(log, 95));
        int arrow = SystemInformation.VerticalScrollBarWidth + LogicalToDeviceUnits(14);
        content.SuspendLayout();
        mode.Width = TextWidth(mode, mode.Items.Cast<string>()) + arrow;
        provider.Width = TextWidth(provider, provider.Items.Cast<string>()) + arrow;
        minutes.Width = TextWidth(minutes, ["4800"]) + arrow;
        code.Width = Em(code, 14); name.Width = Em(name, 24); brainName.Width = Em(brainName, 20);
        int rows(ListBox box, int n) => box.ItemHeight * n + SystemInformation.BorderSize.Height * 4 + LogicalToDeviceUnits(4);
        folders.Height = rows(folders, 4) + SystemInformation.HorizontalScrollBarHeight;
        log.Height = rows(log, 7) + SystemInformation.HorizontalScrollBarHeight;
        brains.Height = rows(brains, 3);
        brainLogin.Height = brainLogin.Font.Height * 4 + LogicalToDeviceUnits(10);
        foreach (var box in new Control[] { folders, log, brains, brainLogin, proxy }) box.Width = width;
        foreach (var label in wrapping.Concat(issues.Controls.OfType<Label>())) label.MaximumSize = new Size(width, 0);
        foreach (Control child in paired.Controls) if (child is Label { AutoSize: true } l && l.Font.Bold == false) l.MaximumSize = new Size(width, 0);
        content.ResumeLayout();
    }

    void ShowDiagnosis(AgentState? state)
    {
        diagnosis = state?.Diagnosis;
        connection.Visible = diagnosis is { Issues.Length: > 0 };
        if (!proxy.Focused) proxy.Text = state?.Proxy ?? "";
        string key = diagnosis == null ? "" : string.Join("|", diagnosis.Issues.Select(i => i.Id + i.Detail));
        if (key == shownDiagnosis) return;
        shownDiagnosis = key;
        issues.SuspendLayout();
        foreach (Control old in issues.Controls.Cast<Control>().ToArray()) { issues.Controls.Remove(old); old.Dispose(); }
        foreach (var issue in diagnosis?.Issues ?? [])
        {
            issues.Controls.Add(new Label
            {
                Text = (issue.Level == "warn" ? "⚠ " : "✖ ") + issue.Title, AutoSize = true, MaximumSize = new Size(560, 0),
                Font = new Font(SystemFonts.MessageBoxFont!, FontStyle.Bold), ForeColor = issue.Level == "warn" ? Color.DarkGoldenrod : Color.Firebrick,
                Margin = new Padding(3, 8, 3, 0)
            });
            issues.Controls.Add(new Label { Text = issue.Detail, AutoSize = true, MaximumSize = new Size(560, 0) });
            issues.Controls.Add(new Label { Text = "How to fix: " + issue.Fix, AutoSize = true, MaximumSize = new Size(560, 0) });
            if (issue.Action == "fix_windows") Row(issues, Button("Fix it (asks for an administrator)", app.FixNetwork));
            if (issue.Action == "proxy") Row(issues, Button("Enter a proxy", () => { proxy.Focus(); return Task.CompletedTask; }));
            if (issue.Action == "trust_cert" && issue.Cert is { } cert) Row(issues, Button("Trust this certificate…", () => TrustCertificate(cert)));
            if (issue.Action == "untrust_cert") Row(issues, Button("Stop trusting it", () => app.Act(new { action = "untrust_cert" })));
        }
        issues.ResumeLayout();
        Fit();
    }

    // Company HTTPS inspection: the person sees who issued the certificate and its fingerprint (IT can confirm it) before
    // the agent accepts that exact certificate; the core checks it is still the one shown.
    Task TrustCertificate(IssueCert cert) =>
        ConfirmTrust(cert) ? app.Act(new { action = "trust_cert", sha256 = cert.Sha256 }) : Task.CompletedTask;

    // Pairing with "My company inspects HTTPS traffic" ticked: trust the network's certificate first, if there is one to trust.
    // False = stop (the core could not read it, or the person said No).
    async Task<bool> TrustBeforePairing()
    {
        Note("Reading the certificate this network shows for Palverse…");
        var (ok, cert) = await app.PreviewCertificate();
        if (!ok) return false;
        if (cert == null) return true;
        if (!ConfirmTrust(cert)) { Note("Not trusted: pairing stopped."); return false; }
        await app.Act(new { action = "trust_cert", sha256 = cert.Sha256 });
        return true;
    }

    bool ConfirmTrust(IssueCert cert)
    {
        string fingerprint = string.Join(":", Enumerable.Range(0, cert.Sha256.Length / 2).Select(i => cert.Sha256.Substring(i * 2, 2).ToUpperInvariant()));
        string text = "Only on your company's network, after checking with IT." + Environment.NewLine + Environment.NewLine
            + $"Palverse Agent will accept this exact certificate for {cert.Host}, although Windows does not trust it. "
            + "The network can then see what the agent sends and receives, screenshots and files included." + Environment.NewLine + Environment.NewLine
            + $"Issued by: {(string.IsNullOrEmpty(cert.Issuer) ? "unknown" : cert.Issuer)}" + Environment.NewLine
            + $"Issued to: {(string.IsNullOrEmpty(cert.Subject) ? "unknown" : cert.Subject)}" + Environment.NewLine
            + $"Valid until: {(string.IsNullOrEmpty(cert.Expires) ? "unknown" : cert.Expires)}" + Environment.NewLine
            + $"SHA-256: {fingerprint}" + Environment.NewLine + Environment.NewLine
            + "Any other certificate is still refused. Trust it?";
        return MessageBox.Show(this, text, Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes;
    }

    Task CopyForIT()
    {
        if (diagnosis == null) return Task.CompletedTask;
        Clipboard.SetText(diagnosis.ItMessage + Environment.NewLine + Environment.NewLine
            + string.Join(Environment.NewLine, diagnosis.Issues.Select(i => $"{i.Title}: {i.Detail}")));
        Note("Copied: paste it into an email or chat to your IT team.");
        return Task.CompletedTask;
    }

    async Task AddFolder()
    {
        using var picker = new FolderBrowserDialog { Description = "Choose a folder Palverse agents may read and write" };
        if (picker.ShowDialog(this) == DialogResult.OK) await app.Act(new { action = "add_folder", path = picker.SelectedPath });
    }

    static void Replace(ListBox box, IEnumerable<string> values)
    {
        var items = values.ToArray();
        if (box.Items.Cast<string>().SequenceEqual(items)) return;
        var selected = box.SelectedItem;
        box.BeginUpdate();
        box.Items.Clear();
        box.Items.AddRange(items);
        if (selected != null) box.SelectedItem = selected;
        box.EndUpdate();
    }

    static Label Heading(string text) => new() { Text = text, AutoSize = true, Font = new Font(SystemFonts.MessageBoxFont!, FontStyle.Bold) };

    static FlowLayoutPanel Section(Control parent, string heading)
    {
        var panel = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false };
        panel.Controls.Add(Heading(heading));
        parent.Controls.Add(panel);
        return panel;
    }

    static void Row(Control parent, params Control[] items)
    {
        var row = new FlowLayoutPanel { AutoSize = true, WrapContents = false };
        row.Controls.AddRange(items);
        parent.Controls.Add(row);
    }

    static Button Button(string text, Func<Task> click)
    {
        var button = new Button { Text = text, AutoSize = true };
        button.Click += async (_, _) => await click();
        return button;
    }
}
