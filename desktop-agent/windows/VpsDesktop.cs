using Microsoft.Win32;
using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace Palverse;

// This operation is deliberately only available in the tray settings, never as a remote job.
internal static class VpsDesktop
{
    const string SettingsKey = @"Software\Palverse Agent";

    internal static bool DefaultEnabled(object? configured, object? productType) =>
        configured is int value ? value == 1 : productType is "ServerNT" or "LanmanNT";

    public static bool Enabled
    {
        get
        {
            try
            {
                using var prefs = Registry.CurrentUser.OpenSubKey(SettingsKey);
                var saved = prefs?.GetValue("UnattendedVps");
                if (saved is int) return DefaultEnabled(saved, null);
                using var product = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\ProductOptions");
                return DefaultEnabled(null, product?.GetValue("ProductType"));
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or System.Security.SecurityException)
            { return false; }
        }
        set
        {
            using var prefs = Registry.CurrentUser.CreateSubKey(SettingsKey);
            prefs.SetValue("UnattendedVps", value ? 1 : 0, RegistryValueKind.DWord);
        }
    }

    [DllImport("kernel32.dll")]
    private static extern uint WTSGetActiveConsoleSessionId();

    [DllImport("wtsapi32.dll", EntryPoint = "WTSQuerySessionInformationW", SetLastError = true)]
    private static extern bool Query(IntPtr server, int session, int field, out IntPtr buffer, out int size);

    [DllImport("wtsapi32.dll")]
    private static extern void WTSFreeMemory(IntPtr buffer);

    private static string SessionUser(int session)
    {
        const int WTSUserName = 5;
        if (!Query(IntPtr.Zero, session, WTSUserName, out var data, out _))
            throw new Win32Exception(Marshal.GetLastWin32Error());
        try { return Marshal.PtrToStringUni(data) ?? ""; }
        finally { WTSFreeMemory(data); }
    }

    public static bool OnConsole {
        get {
            using var self = Process.GetCurrentProcess();
            return self.SessionId == WTSGetActiveConsoleSessionId();
        }
    }

    public static async Task Transfer(Form owner)
    {
        const string title = "Unattended VPS";
        try
        {
            using var self = Process.GetCurrentProcess();
            if (!SystemInformation.TerminalServerSession || self.SessionId <= 0 || OnConsole)
                throw new InvalidOperationException("Use this button from your active Remote Desktop session.");
            if (MessageBox.Show(owner,
                "Disconnect this RDP window and leave your current Windows desktop unlocked on the VPS console?\n\n" +
                "Anyone with console access can see and use this desktop. Only continue on a private VPS you control. " +
                "Your existing Palverse permissions stay in effect. Windows lock policies, sign-out and restart still end desktop access.\n\n" +
                "Reconnect with RDP to return. Save your work before continuing.",
                title, MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                return;

            var console = WTSGetActiveConsoleSessionId();
            if (console == uint.MaxValue || console == self.SessionId)
                throw new InvalidOperationException("No separate console is available. Check your VPS provider's virtual display.");
            if (SessionUser((int)console).Length != 0)
                throw new InvalidOperationException("The console already has a signed-in user. No session was moved.");
            if (!string.Equals(SessionUser(self.SessionId), Environment.UserName, StringComparison.OrdinalIgnoreCase))
                throw new InvalidOperationException("Run Palverse Agent as the user signed in to this RDP session.");

            // Only the calling process's own session. Windows checks permissions and handles elevation.
            var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "tscon.exe"))
            {
                UseShellExecute = true, Verb = "runas",
                WorkingDirectory = Environment.SystemDirectory
            };
            info.ArgumentList.Add(self.SessionId.ToString(System.Globalization.CultureInfo.InvariantCulture));
            info.ArgumentList.Add("/dest:console");
            using var handoff = Process.Start(info) ?? throw new InvalidOperationException("Windows could not start the console transfer.");
            await handoff.WaitForExitAsync();
            if (handoff.ExitCode != 0)
                throw new InvalidOperationException($"Windows refused the console transfer (exit {handoff.ExitCode}). Check console availability and session permissions.");
        }
        catch (Win32Exception ex) when (ex.NativeErrorCode == 1223) { /* UAC cancelled */ }
        catch (Exception ex)
        {
            MessageBox.Show(owner, ex.Message, title, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }
}
