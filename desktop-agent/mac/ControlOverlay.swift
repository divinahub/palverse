// What the person sees while an agent controls this Mac: a frame around the window it works in, a
// "Palverse is working here" bar with a Stop button, and the agent's cursor (navy while it acts, black between actions).
// Same look as the Windows app (windows/ControlOverlay.cs). The core sends where it works on its stdout
// (palverse_agent.py overlay()); the panels never take focus and stay out of screenshots. The agent's own clicks pass
// through; the person's click on Stop is caught by an event tap that skips events the core marked as its own.
import AppKit

private let accent = NSColor(srgbRed: 0x0b / 255, green: 0x6f / 255, blue: 0xe0 / 255, alpha: 1)     // --pv-accent
private let accentHi = NSColor(srgbRed: 0x1f / 255, green: 0x8c / 255, blue: 0xfe / 255, alpha: 1)   // --pv-accent-hi
private let navy = NSColor(srgbRed: 0x01 / 255, green: 0x19 / 255, blue: 0x53 / 255, alpha: 1)       // --pv-bg
private let navyHi = NSColor(srgbRed: 0x0a / 255, green: 0x2a / 255, blue: 0x6b / 255, alpha: 1)     // --pv-panel
let agentEventMark: Int64 = 0x50564147  // palverse_agent.py PV_EVENT_MARK (kCGEventSourceUserData)

final class OverlayPanel: NSPanel {
    init(clickThrough: Bool = true) {
        super.init(contentRect: .zero, styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        isOpaque = false; backgroundColor = .clear; hasShadow = false; ignoresMouseEvents = clickThrough
        level = .screenSaver; isReleasedWhenClosed = false; hidesOnDeactivate = false
        collectionBehavior = [.canJoinAllSpaces, .stationary, .fullScreenAuxiliary, .ignoresCycle]
        sharingType = .none  // not in screenshots (the core also hides the overlay while it takes one)
    }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class FrameView: NSView {
    override func draw(_ dirtyRect: NSRect) {  // a dark line under a theme-blue one, so it shows on any background
        for (color, width) in [(navy, 7.0), (accent, 4.0)] {
            color.setStroke()
            let p = NSBezierPath(rect: bounds.insetBy(dx: width / 2, dy: width / 2)); p.lineWidth = width; p.stroke()
        }
    }
}

final class BarView: NSView {
    static let status = "Palverse is working here"
    static let font = NSFont.systemFont(ofSize: 14, weight: .semibold), small = NSFont.systemFont(ofSize: 13, weight: .semibold)
    static let margin: CGFloat = 10, height: CGFloat = 44
    var hover = false { didSet { if hover != oldValue { needsDisplay = true } } }
    var onClick: (() -> Void)?
    override var isFlipped: Bool { true }

    private static func width(_ s: String, _ f: NSFont) -> CGFloat { ceil((s as NSString).size(withAttributes: [.font: f]).width) }
    static var buttonWidth: CGFloat { 12 + 10 + 7 + width("Stop", small) + 12 }
    static var size: NSSize { NSSize(width: 16 + 16 + 10 + width(status, font) + 18 + buttonWidth + 7 + 2 * margin, height: height + margin) }
    var stopRect: NSRect {  // in this view (top-left origin)
        NSRect(x: bounds.width - Self.margin - 7 - Self.buttonWidth, y: (Self.height - 30) / 2, width: Self.buttonWidth, height: 30)
    }

    override func draw(_ dirtyRect: NSRect) {
        let m = Self.margin, h = Self.height
        let body = NSRect(x: m, y: 0, width: bounds.width - 2 * m, height: h)
        let tab = NSBezierPath()  // square top, round bottom corners: a tab hanging from the frame's top edge
        let r: CGFloat = 14
        tab.move(to: NSPoint(x: body.minX, y: body.minY))
        tab.line(to: NSPoint(x: body.maxX, y: body.minY))
        tab.line(to: NSPoint(x: body.maxX, y: body.maxY - r))
        tab.appendArc(withCenter: NSPoint(x: body.maxX - r, y: body.maxY - r), radius: r, startAngle: 0, endAngle: 90)
        tab.line(to: NSPoint(x: body.minX + r, y: body.maxY))
        tab.appendArc(withCenter: NSPoint(x: body.minX + r, y: body.maxY - r), radius: r, startAngle: 90, endAngle: 180)
        tab.close()
        NSGraphicsContext.saveGraphicsState()
        let shade = NSShadow(); shade.shadowColor = NSColor(white: 0, alpha: 0.45); shade.shadowBlurRadius = 8; shade.shadowOffset = NSSize(width: 0, height: -2)
        shade.set(); accent.setFill(); tab.fill()
        NSGraphicsContext.restoreGraphicsState()
        NSGradient(starting: accentHi, ending: accent)?.draw(in: tab, angle: 90)
        navy.setStroke(); tab.lineWidth = 1.2; tab.stroke()

        // A four-point sparkle: the agent at work.
        let cx = m + 16 + 8, cy = h / 2, sr: CGFloat = 8, w: CGFloat = 2.1
        let star = NSBezierPath()
        star.move(to: NSPoint(x: cx, y: cy - sr))
        for (x, y) in [(cx + w, cy - w), (cx + sr, cy), (cx + w, cy + w), (cx, cy + sr), (cx - w, cy + w), (cx - sr, cy), (cx - w, cy - w)] {
            star.line(to: NSPoint(x: x, y: y))
        }
        star.close(); NSColor.white.setFill(); star.fill()
        let text: [NSAttributedString.Key: Any] = [.font: Self.font, .foregroundColor: NSColor.white]
        let th = (Self.status as NSString).size(withAttributes: text).height
        (Self.status as NSString).draw(at: NSPoint(x: m + 16 + 16 + 10, y: (h - th) / 2), withAttributes: text)

        let b = stopRect
        let pill = NSBezierPath(roundedRect: b, xRadius: 9, yRadius: 9)
        (hover ? navyHi : navy).setFill(); pill.fill()
        if hover { NSColor(white: 1, alpha: 0.6).setStroke(); pill.lineWidth = 1; pill.stroke() }
        NSColor.white.setFill()
        NSBezierPath(roundedRect: NSRect(x: b.minX + 12, y: b.midY - 5, width: 10, height: 10), xRadius: 2, yRadius: 2).fill()
        let label: [NSAttributedString.Key: Any] = [.font: Self.small, .foregroundColor: NSColor.white]
        let lh = ("Stop" as NSString).size(withAttributes: label).height
        ("Stop" as NSString).draw(at: NSPoint(x: b.minX + 12 + 10 + 7, y: b.midY - lh / 2), withAttributes: label)
    }

    // Only when the event tap is unavailable (no Accessibility permission): the bar takes clicks itself.
    override func mouseUp(with event: NSEvent) {
        if event.cgEvent?.getIntegerValueField(.eventSourceUserData) == agentEventMark { return }
        if stopRect.contains(convert(event.locationInWindow, from: nil)) { onClick?() }
    }
}

final class CursorView: NSView {
    static let unit: CGFloat = 1.25, margin: CGFloat = 5
    static let size = NSSize(width: 19 * unit + 2 * margin, height: 28.5 * unit + 2 * margin)
    var active = true { didSet { if active != oldValue { needsDisplay = true } } }
    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {  // navy with a blue glow while it acts, black between actions; a white edge
        let k = Self.unit, m = Self.margin
        let pts: [(CGFloat, CGFloat)] = [(0, 0), (0, 24), (6, 18.5), (10.5, 28.5), (15.5, 26.5), (11, 16.5), (19, 16.5)]
        let arrow = NSBezierPath()
        arrow.move(to: NSPoint(x: m, y: m))
        for (x, y) in pts.dropFirst() { arrow.line(to: NSPoint(x: m + x * k, y: m + y * k)) }
        arrow.close(); arrow.lineJoinStyle = .round
        if active { accentHi.withAlphaComponent(0.35).setStroke(); arrow.lineWidth = 5.5 * k; arrow.stroke() }
        NSColor.white.setStroke(); arrow.lineWidth = 2.2 * k; arrow.stroke()
        (active ? navy : NSColor.black).setFill(); arrow.fill()
    }
}

final class ControlOverlay {
    static let activeSeconds = 0.9    // the cursor stays navy this long after an action, then turns black
    static let lingerSeconds = 12.0   // the overlay stays this long after the last action (the agent thinks between steps)
    var onStop: (() -> Void)?
    private let frame = OverlayPanel(), bar = OverlayPanel(), cursor = OverlayPanel()
    private let frameView = FrameView(), barView = BarView(), cursorView = CursorView()
    private var timer: Timer?
    private var expires = Date.distantPast, activeUntil = Date.distantPast, hiddenUntil = Date.distantPast
    private var scope = "display", target: CGWindowID?, position: CGPoint?
    private var stopCG = CGRect.zero   // the Stop button in global top-left coordinates (as CGEvent locations)
    private var pressing = false
    private var tap: CFMachPort?, tapSource: CFRunLoopSource?

    init(preview: Bool = false) {
        frame.contentView = frameView; bar.contentView = barView; cursor.contentView = cursorView
        if preview { for p in [frame, bar, cursor] { p.sharingType = .readOnly } }  // a demo may be screenshotted
        barView.onClick = { [weak self] in self?.stopPressed() }
    }

    /// One message from the core: {"scope": display | foreground | point | cursor | capture | hide, "point": [x, y]}.
    func update(_ json: String) {
        guard let o = (try? JSONSerialization.jsonObject(with: Data(json.utf8))) as? [String: Any], let next = o["scope"] as? String else { return }
        if next == "hide" { clear(); return }
        if next == "capture" { hiddenUntil = Date().addingTimeInterval(1.5); render(); return }
        guard ["display", "foreground", "point", "cursor"].contains(next) else { return }
        if let p = o["point"] as? [Double], p.count == 2 { position = CGPoint(x: p[0], y: p[1]) }
        if next != "cursor" { scope = next; target = next == "point" ? position.flatMap(windowAt) : nil }
        let now = Date()
        activeUntil = now.addingTimeInterval(Self.activeSeconds); expires = now.addingTimeInterval(Self.lingerSeconds); hiddenUntil = .distantPast
        render()
        if timer == nil { timer = Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { [weak self] _ in self?.render() } }
    }

    // ---- where: windows in global top-left coordinates (CGWindowList); panels in Cocoa's bottom-left ones
    private static func windows(_ option: CGWindowListOption, _ id: CGWindowID = kCGNullWindowID) -> [[String: Any]] {
        (CGWindowListCopyWindowInfo(option, id) as? [[String: Any]]) ?? []
    }
    private static func bounds(_ w: [String: Any]) -> CGRect? {
        guard let d = w[kCGWindowBounds as String] as? NSDictionary else { return nil }
        return CGRect(dictionaryRepresentation: d)
    }
    private func windowAt(_ p: CGPoint) -> CGWindowID? {
        let me = ProcessInfo.processInfo.processIdentifier
        return Self.windows([.optionOnScreenOnly, .excludeDesktopElements]).first {
            ($0[kCGWindowLayer as String] as? Int) == 0 && ($0[kCGWindowOwnerPID as String] as? Int32) != me && (Self.bounds($0)?.contains(p) ?? false)
        }?[kCGWindowNumber as String] as? CGWindowID
    }
    private func targetBounds() -> CGRect? {
        if scope == "point", let id = target { return Self.windows(.optionIncludingWindow, id).first.flatMap(Self.bounds) }
        if scope == "foreground", let pid = NSWorkspace.shared.frontmostApplication?.processIdentifier {
            return Self.windows([.optionOnScreenOnly, .excludeDesktopElements]).first {
                ($0[kCGWindowLayer as String] as? Int) == 0 && ($0[kCGWindowOwnerPID as String] as? Int32) == pid
            }.flatMap(Self.bounds)
        }
        return nil
    }
    private var primaryHeight: CGFloat { NSScreen.screens.first?.frame.height ?? 0 }
    private func cocoa(_ r: CGRect) -> NSRect { NSRect(x: r.minX, y: primaryHeight - r.maxY, width: r.width, height: r.height) }

    private func render() {
        let now = Date()
        if now >= expires { clear(); return }
        let alpha: CGFloat = now < hiddenUntil ? 0 : 1
        let screen = NSScreen.screens.first.map { CGRect(x: 0, y: 0, width: $0.frame.width, height: $0.frame.height) } ?? .zero
        var area = targetBounds() ?? screen
        if area.width < 40 || area.height < 40 { area = screen }
        frame.setFrame(cocoa(area), display: true)

        // The bar hangs from the middle of the frame's top edge (below the menu bar), kept on the screen.
        let size = BarView.size
        let top = max(area.minY, NSScreen.screens.first.map { $0.frame.maxY - $0.visibleFrame.maxY } ?? 0)
        let x = min(max(area.midX - size.width / 2, 0), max(0, screen.maxX - size.width))
        let barCG = CGRect(x: x, y: top, width: size.width, height: size.height)
        bar.setFrame(cocoa(barCG), display: true)
        let s = barView.stopRect
        stopCG = CGRect(x: barCG.minX + s.minX, y: barCG.minY + s.minY, width: s.width, height: s.height)

        if let p = position {
            cursorView.active = now < activeUntil
            let m = CursorView.margin
            cursor.setFrame(cocoa(CGRect(x: p.x - m, y: p.y - m, width: CursorView.size.width, height: CursorView.size.height)), display: true)
            cursor.alphaValue = alpha
            if !cursor.isVisible { cursor.orderFrontRegardless() }
        }
        for panel in [frame, bar] { panel.alphaValue = alpha; if !panel.isVisible { panel.orderFrontRegardless() } }
        if cursor.isVisible { cursor.orderFrontRegardless() }
        if tap == nil { startTap() }
    }

    func clear() {
        timer?.invalidate(); timer = nil
        stopTap()
        for p in [cursor, bar, frame] { p.orderOut(nil) }
        position = nil; pressing = false; barView.hover = false
    }

    private func stopPressed() { clear(); onStop?() }

    // ---- the person's own mouse on Stop (the core's events carry agentEventMark and pass on untouched)
    private func startTap() {
        let mask = CGEventMask((1 << CGEventType.leftMouseDown.rawValue) | (1 << CGEventType.leftMouseUp.rawValue) | (1 << CGEventType.mouseMoved.rawValue))
        let me = Unmanaged.passUnretained(self).toOpaque()
        guard let t = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .headInsertEventTap, options: .defaultTap, eventsOfInterest: mask,
                                        callback: { _, type, event, info in
            guard let info else { return Unmanaged.passUnretained(event) }
            return Unmanaged<ControlOverlay>.fromOpaque(info).takeUnretainedValue().handle(type, event)
        }, userInfo: me) else {
            bar.ignoresMouseEvents = false  // no Accessibility permission: the bar takes the click itself
            return
        }
        bar.ignoresMouseEvents = true
        tap = t; tapSource = CFMachPortCreateRunLoopSource(nil, t, 0)
        CFRunLoopAddSource(CFRunLoopGetMain(), tapSource, .commonModes)
        CGEvent.tapEnable(tap: t, enable: true)
    }

    private func stopTap() {
        if let t = tap { CGEvent.tapEnable(tap: t, enable: false); CFMachPortInvalidate(t) }
        if let s = tapSource { CFRunLoopRemoveSource(CFRunLoopGetMain(), s, .commonModes) }
        tap = nil; tapSource = nil
    }

    private func handle(_ type: CGEventType, _ event: CGEvent) -> Unmanaged<CGEvent>? {
        if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
            if let t = tap { CGEvent.tapEnable(tap: t, enable: true) }
            return Unmanaged.passUnretained(event)
        }
        if event.getIntegerValueField(.eventSourceUserData) == agentEventMark || !bar.isVisible || bar.alphaValue == 0 {
            return Unmanaged.passUnretained(event)
        }
        let over = stopCG.contains(event.location)
        switch type {
        case .mouseMoved: barView.hover = over
        case .leftMouseDown where over: pressing = true; return nil
        case .leftMouseUp where pressing:
            pressing = false
            if over { DispatchQueue.main.async { self.stopPressed() } }
            return nil
        default: break
        }
        return Unmanaged.passUnretained(event)
    }
}
