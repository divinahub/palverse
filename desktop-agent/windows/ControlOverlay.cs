using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Palverse;

// What the person sees while an agent controls this computer: a frame around the window it works in, a
// "Palverse is working here" bar with a Stop button, and the agent's cursor (navy while it acts, black between actions).
// None of it shows in screenshots. The agent's own clicks (injected input) pass through all of it; only the
// person's real click on Stop is caught, by a low-level mouse hook that runs while the overlay shows.
sealed class ControlOverlay : IDisposable
{
    public const string Status = "Palverse is working here";
    static readonly Color Accent = Color.FromArgb(0x0b, 0x6f, 0xe0);   // --pv-accent
    static readonly Color AccentHi = Color.FromArgb(0x1f, 0x8c, 0xfe); // --pv-accent-hi
    static readonly Color Navy = Color.FromArgb(0x01, 0x19, 0x53);     // --pv-bg
    static readonly Color NavyHi = Color.FromArgb(0x0a, 0x2a, 0x6b);   // --pv-panel
    const int ActiveMs = 900;    // the cursor stays navy this long after an action, then turns black
    const int LingerMs = 12000;  // the overlay stays this long after the last action (the agent thinks between steps)

    readonly FrameForm border = new();
    readonly LayeredForm bar = new();
    readonly LayeredForm cursor = new();
    readonly System.Windows.Forms.Timer timer = new() { Interval = 50 };
    readonly LowLevelMouseProc hookProc;
    IntPtr hook;
    long expires, activeUntil;
    string scope = "display";
    IntPtr target;
    Point? position;
    Rectangle stopLocal, stop;   // the Stop button: in the bar's image, and on the screen
    bool hover, pressing;
    (bool, int)? barDrawn, cursorDrawn;
    Point cursorTip;

    public event Action? StopRequested;
    public static bool Capturable;  // --overlay-demo only: let screen captures show the overlay

    public ControlOverlay()
    {
        hookProc = MouseHook;
        timer.Tick += (_, _) => Render();
    }

    public void Update(string json)
    {
        try
        {
            using var message = JsonDocument.Parse(json);
            var root = message.RootElement;
            string? next = root.GetProperty("scope").GetString();
            if (next == "hide")
            {
                Clear();
                return;
            }
            if (next is not ("display" or "foreground" or "point" or "cursor")) return;
            if (root.GetProperty("point") is { ValueKind: JsonValueKind.Array } point)
                position = new Point(point[0].GetInt32(), point[1].GetInt32());
            if (next != "cursor")
            {
                scope = next;
                target = next == "point" && position is Point hit
                    ? GetAncestor(WindowFromPoint(hit), 2) : IntPtr.Zero; // GA_ROOT
            }
            long now = Environment.TickCount64;
            activeUntil = now + ActiveMs;
            expires = now + LingerMs;
            Render();
            timer.Start();
        }
        catch (Exception ex) when (ex is JsonException or InvalidOperationException or
            KeyNotFoundException or IndexOutOfRangeException or FormatException) { }
    }

    void Render()
    {
        long now = Environment.TickCount64;
        if (now >= expires)
        {
            Clear();
            return;
        }
        IntPtr window = scope == "foreground" ? GetForegroundWindow() : target;
        Rectangle bounds = Screen.PrimaryScreen!.Bounds;
        if (window != IntPtr.Zero && window != GetShellWindow() &&
            window != GetDesktopWindow() && IsWindowVisible(window))
        {
            // DWM's visible frame excludes the invisible resize margins.
            if (DwmGetWindowAttribute(window, 9, out var frame, Marshal.SizeOf<NativeRect>()) != 0)
                GetWindowRect(window, out frame);
            var visible = Rectangle.Intersect(Rectangle.FromLTRB(frame.Left, frame.Top, frame.Right, frame.Bottom),
                SystemInformation.VirtualScreen);
            if (visible.Width > 0 && visible.Height > 0) bounds = visible;
        }
        border.Display(bounds);

        // The bar hangs from the middle of the frame's top edge, kept on the screen.
        int dpi = bar.DeviceDpi;
        if (barDrawn != (hover, dpi))
        {
            bar.SetImage(PaintBar(dpi / 96f, hover, out stopLocal));
            barDrawn = (hover, dpi);
        }
        var screen = SystemInformation.VirtualScreen;
        var size = bar.ImageSize;
        var at = new Point(Math.Clamp(bounds.Left + (bounds.Width - size.Width) / 2, screen.Left, Math.Max(screen.Left, screen.Right - size.Width)),
            bounds.Top);
        bar.Place(at);
        stop = new Rectangle(at.X + stopLocal.X, at.Y + stopLocal.Y, stopLocal.Width, stopLocal.Height);

        if (position is Point p)
        {
            bool active = now < activeUntil;
            int cdpi = cursor.DeviceDpi;
            if (cursorDrawn != (active, cdpi))
            {
                cursor.SetImage(PaintCursor(CursorUnit(cdpi), active, out cursorTip));
                cursorDrawn = (active, cdpi);
            }
            cursor.Place(new Point(p.X - cursorTip.X, p.Y - cursorTip.Y));
        }
        if (hook == IntPtr.Zero)
            hook = SetWindowsHookEx(14, hookProc, GetModuleHandle(null), 0); // WH_MOUSE_LL
    }

    // The person's own mouse (not the agent's injected input): hover and click on Stop. Clicks on Stop go no further.
    IntPtr MouseHook(int code, IntPtr message, IntPtr data)
    {
        if (code >= 0 && bar.Visible)
        {
            var info = Marshal.PtrToStructure<MouseInfo>(data);
            if ((info.Flags & 0x3) == 0) // neither LLMHF_INJECTED nor LLMHF_LOWER_IL_INJECTED
            {
                var p = new Point(info.X, info.Y);
                bool over = stop.Contains(p);
                switch ((int)message)
                {
                    case 0x200: hover = over; break; // WM_MOUSEMOVE: redrawn on the next tick
                    case 0x201 when over: pressing = true; return 1; // WM_LBUTTONDOWN
                    case 0x202 when pressing: // WM_LBUTTONUP
                        pressing = false;
                        if (over) border.BeginInvoke(() =>
                        {
                            Clear();
                            StopRequested?.Invoke();
                        });
                        return 1;
                }
            }
        }
        return CallNextHookEx(hook, code, message, data);
    }

    public void Clear()
    {
        timer.Stop();
        if (hook != IntPtr.Zero)
        {
            UnhookWindowsHookEx(hook);
            hook = IntPtr.Zero;
        }
        cursor.Hide();
        bar.Hide();
        border.Hide();
        position = null;
        hover = pressing = false;
    }

    public void Dispose()
    {
        Clear();
        timer.Dispose();
        cursor.Dispose();
        bar.Dispose();
        border.Dispose();
    }

    // ---- drawing (also used by "Palverse Agent.exe --overlay-preview DIR", which writes these as PNG files)

    // One arrow unit in pixels: 1.6 times the system cursor, scaled with the display (96 dpi = 100%).
    public static float CursorUnit(int dpi) => 1.6f * dpi / 96f;

    static GraphicsPath Rounded(RectangleF r, float top, float bottom)
    {
        var path = new GraphicsPath();
        if (top > 0)
        {
            path.AddArc(r.Left, r.Top, 2 * top, 2 * top, 180, 90);
            path.AddArc(r.Right - 2 * top, r.Top, 2 * top, 2 * top, 270, 90);
        }
        else path.AddLine(r.Left, r.Top, r.Right, r.Top);
        path.AddArc(r.Right - 2 * bottom, r.Bottom - 2 * bottom, 2 * bottom, 2 * bottom, 0, 90);
        path.AddArc(r.Left, r.Bottom - 2 * bottom, 2 * bottom, 2 * bottom, 90, 90);
        path.CloseFigure();
        return path;
    }

    // The bar: a theme-blue tab (square top, round bottom corners) with a soft shadow, a sparkle, the status and Stop.
    // Returns an ARGB image; `button` is the Stop button's place in it.
    public static Bitmap PaintBar(float s, bool hover, out Rectangle button)
    {
        using var font = new Font("Segoe UI Semibold", 15 * s, GraphicsUnit.Pixel);
        using var small = new Font("Segoe UI Semibold", 14 * s, GraphicsUnit.Pixel);
        var format = StringFormat.GenericTypographic;
        SizeF text, label;
        using (var probe = new Bitmap(1, 1))
        using (var g0 = Graphics.FromImage(probe))
        {
            g0.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            text = g0.MeasureString(Status, font, int.MaxValue, format);
            label = g0.MeasureString("Stop", small, int.MaxValue, format);
        }
        float m = 10 * s, h = 46 * s, padL = 16 * s, icon = 16 * s, gap = 10 * s, gap2 = 18 * s, padR = 8 * s;
        float bh = 30 * s, bpad = 12 * s, sq = 10 * s, bgap = 7 * s;
        float bw = bpad + sq + bgap + label.Width + bpad;
        float width = padL + icon + gap + text.Width + gap2 + bw + padR;
        var image = new Bitmap((int)Math.Ceiling(width + 2 * m), (int)Math.Ceiling(h + m), PixelFormat.Format32bppArgb);
        using var g = Graphics.FromImage(image);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;

        var body = new RectangleF(m, 0, width, h);
        for (int i = 4; i >= 1; i--) // the shadow: a few faint layers under the tab
        {
            float grow = i * 2 * s;
            using var shade = Rounded(new RectangleF(body.X - grow / 2, 0, body.Width + grow, body.Height + grow), 0, 14 * s + grow);
            using var brush = new SolidBrush(Color.FromArgb(22, 0, 8, 30));
            g.FillPath(brush, shade);
        }
        using (var tab = Rounded(body, 0, 14 * s))
        {
            using var fill = new LinearGradientBrush(body, AccentHi, Accent, LinearGradientMode.Vertical);
            g.FillPath(fill, tab);
            using var line = new Pen(Navy, Math.Max(1, 1.2f * s));
            g.DrawPath(line, tab);
        }

        // A four-point sparkle: the agent at work.
        float cx = m + padL + icon / 2, cy = h / 2, r = icon / 2, w = icon * 0.13f;
        using (var star = new GraphicsPath())
        {
            star.AddPolygon(new PointF[] { new(cx, cy - r), new(cx + w, cy - w), new(cx + r, cy), new(cx + w, cy + w),
                new(cx, cy + r), new(cx - w, cy + w), new(cx - r, cy), new(cx - w, cy - w) });
            g.FillPath(Brushes.White, star);
        }
        g.DrawString(Status, font, Brushes.White, m + padL + icon + gap, (h - text.Height) / 2, format);

        var stopRect = new RectangleF(m + width - padR - bw, (h - bh) / 2, bw, bh);
        using (var pill = Rounded(stopRect, 9 * s, 9 * s))
        {
            using var fill = new SolidBrush(hover ? NavyHi : Navy);
            g.FillPath(fill, pill);
            if (hover)
            {
                using var ring = new Pen(Color.FromArgb(160, 255, 255, 255), Math.Max(1, s));
                g.DrawPath(ring, pill);
            }
        }
        using (var square = Rounded(new RectangleF(stopRect.X + bpad, stopRect.Y + (bh - sq) / 2, sq, sq), 2 * s, 2 * s))
            g.FillPath(Brushes.White, square);
        g.DrawString("Stop", small, Brushes.White, stopRect.X + bpad + sq + bgap, stopRect.Y + (bh - label.Height) / 2, format);
        button = Rectangle.Round(stopRect);
        return image;
    }

    // The agent's arrow: navy with a blue glow while it acts, black between actions; a white edge shows on any screen.
    // `tip` is the arrow's point in the image.
    public static Bitmap PaintCursor(float k, bool active, out Point tip)
    {
        float margin = 4 * k;
        PointF[] arrow = [new(0, 0), new(0, 24), new(6, 18.5f), new(10.5f, 28.5f),
            new(15.5f, 26.5f), new(11, 16.5f), new(19, 16.5f)];
        for (int i = 0; i < arrow.Length; i++) arrow[i] = new PointF(margin + arrow[i].X * k, margin + arrow[i].Y * k);
        var image = new Bitmap((int)Math.Ceiling(19 * k + 2 * margin), (int)Math.Ceiling(28.5f * k + 2 * margin), PixelFormat.Format32bppArgb);
        using var g = Graphics.FromImage(image);
        g.SmoothingMode = SmoothingMode.AntiAlias;
        g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        if (active)
        {
            using var glow = new Pen(Color.FromArgb(90, AccentHi), 4.5f * k) { LineJoin = LineJoin.Round };
            g.DrawPolygon(glow, arrow);
        }
        using var edge = new Pen(Color.White, Math.Max(2, 1.6f * k)) { LineJoin = LineJoin.Round };
        using var fill = new SolidBrush(active ? Navy : Color.Black);
        g.DrawPolygon(edge, arrow);
        g.FillPolygon(fill, arrow);
        tip = Point.Round(arrow[0]);
        return image;
    }

    // ---- windows

    // The frame: a colour-keyed window (no anti-aliasing: blended edge pixels would show the key as a pink fringe).
    sealed class FrameForm : Form
    {
        public FrameForm()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
            BackColor = TransparencyKey = Color.Fuchsia;
            DoubleBuffered = true;
        }

        protected override bool ShowWithoutActivation => true;

        protected override CreateParams CreateParams
        {
            get
            {
                var parameters = base.CreateParams;
                parameters.ExStyle |= 0x080800A0; // WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT
                return parameters;
            }
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            if (!Capturable) SetWindowDisplayAffinity(Handle, 0x11); // WDA_EXCLUDEFROMCAPTURE
        }

        public void Display(Rectangle bounds)
        {
            if (Bounds != bounds)
            {
                Bounds = bounds;
                Invalidate();
            }
            if (!Visible) Show();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.None;
            float s = DeviceDpi / 96f;
            var frame = ClientRectangle;
            frame.Width--;
            frame.Height--;
            // A dark line under a theme-blue one, so it shows on any background.
            using var shadow = new Pen(Navy, 7 * s) { Alignment = PenAlignment.Inset };
            using var outline = new Pen(Accent, 4 * s) { Alignment = PenAlignment.Inset };
            g.DrawRectangle(shadow, frame);
            g.DrawRectangle(outline, frame);
        }
    }

    // A per-pixel-alpha window (anti-aliased edges and shadows) that clicks pass through: the bar and the cursor.
    sealed class LayeredForm : Form
    {
        Bitmap? image;
        Point at;
        bool fresh;

        public LayeredForm()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            ShowInTaskbar = false;
            TopMost = true;
        }

        public Size ImageSize => image?.Size ?? Size.Empty;

        protected override bool ShowWithoutActivation => true;

        protected override CreateParams CreateParams
        {
            get
            {
                var parameters = base.CreateParams;
                // WS_EX_NOACTIVATE | WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_TOPMOST
                parameters.ExStyle |= 0x080800A8;
                return parameters;
            }
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            if (!Capturable) SetWindowDisplayAffinity(Handle, 0x11); // WDA_EXCLUDEFROMCAPTURE
        }

        public void SetImage(Bitmap next)
        {
            image?.Dispose();
            image = next;
            fresh = true;
        }

        public void Place(Point location)
        {
            if (image is null || (!fresh && location == at && Visible)) return;
            if (!Visible) Bounds = new Rectangle(location, image.Size);
            IntPtr screen = GetDC(IntPtr.Zero), memory = CreateCompatibleDC(screen);
            IntPtr bitmap = image.GetHbitmap(Color.FromArgb(0)), old = SelectObject(memory, bitmap);
            try
            {
                var size = new NativeSize { Width = image.Width, Height = image.Height };
                var source = new Point(0, 0);
                var blend = new BlendFunction { SourceConstantAlpha = 255, AlphaFormat = 1 }; // AC_SRC_ALPHA
                UpdateLayeredWindow(Handle, screen, ref location, ref size, memory, ref source, 0, ref blend, 2); // ULW_ALPHA
            }
            finally
            {
                SelectObject(memory, old);
                DeleteObject(bitmap);
                DeleteDC(memory);
                ReleaseDC(IntPtr.Zero, screen);
            }
            at = location;
            fresh = false;
            if (!Visible) Show();
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing) image?.Dispose();
            base.Dispose(disposing);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct NativeRect { public int Left, Top, Right, Bottom; }

    [StructLayout(LayoutKind.Sequential)]
    struct NativeSize { public int Width, Height; }

    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    struct BlendFunction { public byte BlendOp, BlendFlags, SourceConstantAlpha, AlphaFormat; }

    [StructLayout(LayoutKind.Sequential)]
    struct MouseInfo { public int X, Y; public uint MouseData, Flags, Time; public IntPtr ExtraInfo; }

    delegate IntPtr LowLevelMouseProc(int code, IntPtr message, IntPtr data);

    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point point);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr window, uint flags);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr window);
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr window, out NativeRect bounds);
    [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr window, uint attribute, out NativeRect bounds, int size);
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetWindowsHookEx(int id, LowLevelMouseProc proc, IntPtr module, uint thread);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr hook);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr hook, int code, IntPtr message, IntPtr data);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandle(string? name);
    [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr window, IntPtr screenDc, ref Point destination, ref NativeSize size,
        IntPtr sourceDc, ref Point source, int key, ref BlendFunction blend, int flags);
    [DllImport("user32.dll")] static extern IntPtr GetDC(IntPtr window);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr window, IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr item);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr item);
}
