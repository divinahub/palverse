// Palverse Agent for macOS: a native menu-bar app around the shared core (palverse_agent.py, bundled in Resources).
// Native settings communicate with the bundled core through inherited pipes.
// "Open at login" uses macOS's own login items. Built by build_app.sh (swiftc; macOS 13+). Windows gets its own native app.
import AppKit
import ServiceManagement
import SwiftUI

struct LogItem: Decodable, Identifiable {
    let t: Double; let who: String?; let what: String?; let status: String?; let error: String?
    var id: Double { t }
}

struct LocalBrain: Decodable, Identifiable { let id: String; let name: String }

// Why the agent cannot reach Palverse (palverse_agent.py diagnose), shown under Connection with what fixes each problem.
struct Issue: Decodable, Identifiable {
    let id: String; let level: String; let title: String; let detail: String; let fix: String; let action: String?; let it: Bool
}
struct Diagnosis: Decodable { let checked: Double; let proxy: String?; let issues: [Issue]; let it_message: String? }

struct AgentState: Decodable {
    let login_service: Bool?
    let remote_control: Bool?
    let permissions: [String: Bool]?
    let listed_as: String?
    let version: String; let paired: Bool; let name: String?; let server: String; let status: String; let error: String?
    let local_chrome: Bool; let local_brains: [LocalBrain]; let brain_login: String
    let paused: Bool; let mode: String; let session_min: Int; let folders: [String]; let sessions: [String: Int]; let log: [LogItem]
    let diagnosis: Diagnosis?; let proxy: String?; let notify: Bool?  // nil: a core older than 0.9.9 (notifications on)
}

final class Agent: ObservableObject {
    @Published var state: AgentState?
    @Published var note = ""
    @Published var statusIssue = ""
    @Published var duplicateServer = ""
    @Published var duplicateTarget = ""
    private var warned = ""

    func showDuplicate() {
        let server = duplicateServer, target = duplicateTarget
        guard !server.isEmpty else { return }
        let alert = NSAlert()
        alert.messageText = "An agent is already running on this Mac"
        alert.informativeText = "Server: " + server + "\n\n" + (target.isEmpty
            ? "Quit the existing agent from its original app or account. This copy will wait."
            : "Keep the current agent or stop it and let this app take over. Stopping it may interrupt active work. Your pairing will be preserved.")
        alert.addButton(withTitle: "Keep Existing")
        if !target.isEmpty { alert.addButton(withTitle: "Stop and Take Over").hasDestructiveAction = true }
        if alert.runModal() == .alertSecondButtonReturn && target == duplicateTarget && server == duplicateServer {
            act(["action": "takeover", "target": target, "server": server])
        }
    }
    private var preferences: NSWindow?

    @MainActor func showSettings() {
        NSApp.activate(ignoringOtherApps: true)
        if let preferences { preferences.makeKeyAndOrderFront(nil); return }
        let window = NSWindow(contentViewController: NSHostingController(rootView: SettingsView(agent: self)))
        window.title = "Palverse Agent Settings"
        window.isRestorable = false
        window.isReleasedWhenClosed = false
        window.setContentSize(NSSize(width: 600, height: 660))
        window.center()
        preferences = window
        window.makeKeyAndOrderFront(nil)
    }
    @Published var atLogin = SMAppService.mainApp.status == .enabled
    private var core: Process?
    private let demo = CommandLine.arguments.contains("--overlay-demo")  // shows the overlay at work, without the core
    private lazy var overlay = ControlOverlay(preview: demo)
    private var input: FileHandle?
    private var requests: [String: ([String: Any]) -> Void] = [:]
    @Published var acting = false
    private var refreshing = false
    private var quitting = false

    init() {
        overlay.onStop = { [weak self] in self?.act(["action": "stop"]) }
        if demo { runDemo(); return }
        launchCore()
        Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in self?.refresh() }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1) { self.refresh() }
    }

    // ---- the core (palverse_agent.py) as a child process
    private func python() -> String? {  // the app's own Python (build_app.sh); an installed one only if it is missing
        #if arch(arm64)
        let cpu = "arm64"
        #else
        let cpu = "x86_64"
        #endif
        if let res = Bundle.main.resourcePath, FileManager.default.isExecutableFile(atPath: "\(res)/python/\(cpu)/bin/python3") {
            return "\(res)/python/\(cpu)/bin/python3"
        }
        return ["/Library/Frameworks/Python.framework/Versions/Current/bin/python3", "/opt/homebrew/bin/python3", "/usr/local/bin/python3", "/usr/bin/python3"]
            .first { FileManager.default.isExecutableFile(atPath: $0) }
    }

    func launchCore() {
        guard let py = python(), let script = Bundle.main.path(forResource: "palverse_agent", ofType: "py") else {
            note = "Palverse Agent is incomplete (its Python is missing): download it again from Palverse."; return
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: py)
        p.arguments = ["-B", script, "run", "--no-open"]
        var env = ProcessInfo.processInfo.environment
        env["PALVERSE_AGENT_APP"] = Bundle.main.executablePath ?? ""
        env["PALVERSE_NATIVE"] = "1"
        // Never write .pyc files into the bundle: a file added after signing breaks the seal and macOS calls the app damaged.
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        // The core writes overlay messages (where it works) on its stdout after this prefix; other lines are its log.
        let channel = "palverse-overlay-\(UUID().uuidString):"
        env["PALVERSE_OVERLAY_CHANNEL"] = channel
        let ipc = "palverse-ipc-\(UUID().uuidString):"
        env["PALVERSE_IPC_CHANNEL"] = ipc
        p.environment = env
        let stdin = Pipe(); p.standardInput = stdin
        let out = Pipe(); p.standardOutput = out
        var pending = Data()
        out.fileHandleForReading.readabilityHandler = { [weak self] h in
            let chunk = h.availableData
            if chunk.isEmpty { h.readabilityHandler = nil; return }
            pending.append(chunk)
            while let nl = pending.firstIndex(of: 0x0A) {
                let line = String(decoding: pending[pending.startIndex..<nl], as: UTF8.self)
                pending.removeSubrange(pending.startIndex...nl)
                if line.hasPrefix(channel) {
                    let msg = String(line.dropFirst(channel.count))
                    DispatchQueue.main.async { self?.overlay.update(msg) }
                } else if line.hasPrefix(ipc) {
                    let bytes = Data(line.dropFirst(ipc.count).utf8)
                    DispatchQueue.main.async { self?.receive(bytes) }
                } else { FileHandle.standardOutput.write(Data((line + "\n").utf8)) }
            }
        }
        let started = Date()
        p.terminationHandler = { [weak self] _ in  // restart it; slowly when it stops at once (e.g. another copy already runs)
            let replaced = p.terminationReason == .exit && p.terminationStatus == 73
            let wait = Date().timeIntervalSince(started) < 10 ? 30.0 : 3.0
            DispatchQueue.main.async {
                guard let self, self.core === p else { return }
                self.overlay.clear()
                self.input = nil
                self.state = nil
                self.statusIssue = replaced ? "Another Palverse app took over this agent." : "Agent stopped. Check for another running copy. Retrying automatically."
                let pending = Array(self.requests.values)
                self.requests.removeAll()
                for done in pending { done(["error": "The bundled agent stopped."]) }
            }
            if replaced { return }
            DispatchQueue.main.asyncAfter(deadline: .now() + wait) { if let s = self, !s.quitting { s.launchCore() } }
        }
        do { try p.run(); core = p; input = stdin.fileHandleForWriting } catch { note = "Could not start the agent: \(error.localizedDescription)" }
    }

    // --overlay-demo: the agent "works" in the frontmost window: a few clicks, with pauses (the cursor turns black between them).
    private func runDemo() {
        let points: [[Double]] = [[380, 420], [720, 300], [980, 560], [560, 640]]
        for (i, p) in points.enumerated() {
            DispatchQueue.main.asyncAfter(deadline: .now() + 1 + Double(i) * 3) {
                self.overlay.update("{\"scope\": \"foreground\", \"point\": [\(p[0]), \(p[1])]}")
            }
        }
    }

    func quit() { quitting = true; core?.terminate(); NSApp.terminate(nil) }

    private func receive(_ bytes: Data) {
        guard let response = (try? JSONSerialization.jsonObject(with: bytes)) as? [String: Any],
              let id = response["id"] as? String, let payload = response["data"] as? [String: Any] else { return }
        requests.removeValue(forKey: id)?(payload)
    }

    private func call(_ action: [String: Any]? = nil, done: @escaping ([String: Any]) -> Void) {
        guard let input, core?.isRunning == true else { done(["error": "The bundled agent is starting."]); return }
        let id = UUID().uuidString
        do {
            var bytes = try JSONSerialization.data(withJSONObject: ["id": id, "action": action as Any? ?? NSNull()])
            bytes.append(10)
            requests[id] = done
            try input.write(contentsOf: bytes)
            DispatchQueue.main.asyncAfter(deadline: .now() + (action == nil ? 6 : 45)) { [weak self] in
                self?.requests.removeValue(forKey: id)?(["error": "The bundled agent did not answer."])
            }
        } catch {
            requests.removeValue(forKey: id)
            done(["error": error.localizedDescription])
        }
    }

    func refresh() {
        atLogin = SMAppService.mainApp.status == .enabled
        guard !refreshing, !acting else { return }
        refreshing = true
        call { payload in
            self.refreshing = false
            self.duplicateServer = payload["duplicate"] as? String ?? ""
            self.duplicateTarget = payload["target"] as? String ?? ""
            let key = self.duplicateServer + "|" + self.duplicateTarget
            if self.duplicateServer.isEmpty { self.warned = "" }
            else if self.warned != key {
                self.warned = key
                DispatchQueue.main.async { self.showDuplicate() }
            }
            do {
                let data = try JSONSerialization.data(withJSONObject: payload)
                self.state = try JSONDecoder().decode(AgentState.self, from: data)
                self.statusIssue = ""
            } catch {
                self.state = nil
                if self.input != nil {
                    self.statusIssue = payload["error"] as? String ?? "Could not read agent status. Retrying…"
                }
            }
        }
    }

    func act(_ action: [String: Any]) {
        if demo { return }
        let stop = action["action"] as? String == "stop"
        guard stop || !acting else { return }
        if !stop { acting = true }
        note = "Working…"
        call(action) { payload in
            if !stop { self.acting = false }
            self.note = (payload["note"] as? String) ?? (payload["error"] as? String) ?? ""
            self.refresh()
        }
    }

    // ---- native: folders, permissions, login item
    func addFolder() {
        let p = NSOpenPanel()
        p.canChooseFiles = false; p.canChooseDirectories = true; p.allowsMultipleSelection = false
        p.message = "A folder Palverse agents may read and write"; p.prompt = "Allow"
        NSApp.activate(ignoringOtherApps: true)
        if p.runModal() == .OK, let u = p.url { act(["action": "add_folder", "path": u.path]) }
    }

    func setAtLogin(_ on: Bool) {
        if on && state?.paired == true { act(["action": "service_off"]) }  // the older LaunchAgent would start a second copy
        do { if on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() } }
        catch { note = "Login item: \(error.localizedDescription) (move Palverse Agent to Applications first)" }
        atLogin = SMAppService.mainApp.status == .enabled
    }
}

struct StatusDot: View {
    let state: AgentState?
    var body: some View {
        let (c, t): (Color, String) = {
            guard let s = state else { return (.gray, "Starting…") }
            if !s.paired { return (.orange, "Not paired") }
            if s.paused { return (.orange, "Paused") }
            return s.status == "online" ? (.green, "Online") : (.red, s.status.capitalized)
        }()
        return HStack(spacing: 6) { Circle().fill(c).frame(width: 9, height: 9); Text(t) }
    }
}

struct SettingsView: View {
    @ObservedObject var agent: Agent
    @State private var code = ""
    @State private var name = ""
    @State private var brainName = ""
    @State private var brainType = "codex"
    @State private var proxy: String?

    var body: some View {
        VStack(spacing: 8) {
            TabView {
                general.tabItem { Label("General", systemImage: "gearshape") }
                paired { remote($0) }.tabItem { Label("Remote Control", systemImage: "desktopcomputer") }
                paired { access($0) }.tabItem { Label("Access", systemImage: "folder") }
                paired { history($0) }.tabItem { Label("Activity", systemImage: "clock") }
            }
            HStack {
                if !agent.note.isEmpty { Text(agent.note).lineLimit(3) }
                Spacer()
                Text("Palverse Agent \(agent.state?.version ?? "")")
            }.font(.caption).foregroundStyle(.secondary)
        }
        .padding(16)
        .frame(minWidth: 560, minHeight: 510)
    }

    private func paired<Content: View>(@ViewBuilder _ content: (AgentState) -> Content) -> some View {
        Form {
            if let state = agent.state, state.paired {
                content(state)
            } else {
                Text(agent.state == nil ? "Check the agent status in General." : "Pair this Mac in General first.")
                    .foregroundStyle(.secondary)
            }
        }.formStyle(.grouped)
    }

    private var general: some View {
        Form {
            if let d = agent.state?.diagnosis, !d.issues.isEmpty {
                Section("Connection") {
                    ForEach(d.issues) { i in
                        VStack(alignment: .leading, spacing: 3) {
                            Text((i.level == "warn" ? "⚠︎ " : "✖︎ ") + i.title).font(.headline).foregroundStyle(i.level == "warn" ? .orange : .red)
                            Text(i.detail).foregroundStyle(.secondary)
                            Text("How to fix: " + i.fix)
                        }
                    }
                    HStack {
                        TextField("Proxy, if the network needs one: http://host:port", text: Binding(
                            get: { proxy ?? agent.state?.proxy ?? "" }, set: { proxy = $0 }))
                        Button("Save proxy") { agent.act(["action": "proxy", "proxy": proxy ?? agent.state?.proxy ?? ""]); proxy = nil }
                    }
                    HStack {
                        Button("Check again") { agent.act(["action": "diagnose"]) }.buttonStyle(.borderedProminent)
                        if d.issues.contains(where: { $0.it }) {
                            Button("Copy message for IT") {
                                let text = (d.it_message ?? "") + "\n\n" + d.issues.map { "\($0.title): \($0.detail)" }.joined(separator: "\n")
                                NSPasteboard.general.clearContents(); NSPasteboard.general.setString(text, forType: .string)
                                agent.note = "Copied: paste it into an email or chat to your IT team."
                            }
                        }
                        Spacer()
                        Text(agent.note).foregroundStyle(.secondary).font(.callout)
                    }
                }
            }
            if let s = agent.state, !s.paired {
                Section("Pair this Mac") {
                    Text("In Palverse: Agent Settings → Capabilities → Computers → Add a computer, then enter the code.").foregroundStyle(.secondary)
                    TextField("Code", text: $code)
                    TextField("Name (optional)", text: $name)
                    Button("Pair") { agent.act(["action": "pair", "code": code.uppercased(), "name": name]) }.buttonStyle(.borderedProminent)
                }
            } else if let s = agent.state {
                Section {
                    HStack { Text("💻 \(s.name ?? "This Mac")").font(.headline); Spacer(); StatusDot(state: s)
                        Button(s.paused ? "Resume" : "Pause") { agent.act(["action": s.paused ? "resume" : "pause"]) } }
                    if let e = s.error { Text(e).foregroundStyle(.red).font(.callout) }
                }
                if s.login_service == true {
                    Section("Background service") {
                        Text("This Mac is using the existing Palverse service. It keeps running when you quit the app.")
                    }
                }
                Section("Start automatically") {
                    Toggle("Open Palverse Agent at login", isOn: Binding(get: { agent.atLogin }, set: { agent.setAtLogin($0) }))
                }
                Section { HStack { Text("Forget the pairing on this Mac (also remove it in Palverse).").foregroundStyle(.secondary); Spacer()
                    Button("Unpair", role: .destructive) { agent.act(["action": "unpair"]) } } }
            } else {
                Text(agent.statusIssue.isEmpty ? (agent.note.isEmpty ? "Starting the agent…" : agent.note) : agent.statusIssue)
            }
        }.formStyle(.grouped)
    }

    @ViewBuilder private func remote(_ s: AgentState) -> some View {
        if let enabled = s.remote_control {
            Section {
                Toggle("Enable Remote Control", isOn: Binding(get: { enabled }, set: {
                    agent.act(["action": "remote_control", "enabled": $0])
                })).toggleStyle(.switch).disabled(agent.acting)
                Text("Allow agents to see your screen, open apps and use the mouse and keyboard. Chat works with this off.")
                    .foregroundStyle(.secondary)
            }
            if enabled {
                Section("macOS permissions") {
                    permission(s, "accessibility", "Accessibility", "Mouse and keyboard")
                    permission(s, "screen", "Screen Recording", "Screenshots")
                    Text("In System Settings, enable “\(s.listed_as ?? "Palverse Agent")”. Restart the agent if macOS asks.")
                        .foregroundStyle(.secondary).font(.callout)
                }.disabled(agent.acting)
                Section {
                    Text("Move the pointer to the top-left corner to stop control. Turning Remote Control off blocks new requests even if macOS permissions remain granted.")
                }
            }
        } else {
            Section("Update required") {
                Text("The running agent is older and cannot enforce this setting. Switch to this app or update the background service.")
                if !agent.duplicateTarget.isEmpty {
                    Button("Review running agent…") { agent.showDuplicate() }
                }
            }
        }
        Section("Local Tools") {
            Text("Remote Chrome and local brains work even when Remote Control is off.").font(.callout).foregroundStyle(.secondary)
            Toggle("Enable Remote Chrome", isOn: Binding(get: { s.local_chrome },
                set: { agent.act(["action": "local_chrome", "enabled": $0]) })).toggleStyle(.switch)
            Picker("Provider", selection: $brainType) {
                Text("Codex").tag("codex")
                Text("Claude Code").tag("claude_code")
            }
            TextField("Brain name (optional)", text: $brainName)
            Button("Add Brain") { agent.act(["action": "local_brain_add", "type": brainType, "name": brainName]) }
            ForEach(s.local_brains) { brain in
                HStack {
                    Text(brain.name)
                    Spacer()
                    Button("Sign in") { agent.act(["action": "local_brain_login", "id": brain.id]) }
                    Button("Remove") { agent.act(["action": "local_brain_remove", "id": brain.id]) }
                }
            }
            if !s.brain_login.isEmpty { Text(s.brain_login).textSelection(.enabled) }
        }
        .disabled(agent.acting)
    }

    private func permission(_ s: AgentState, _ key: String, _ title: String, _ purpose: String) -> some View {
        HStack {
            VStack(alignment: .leading) {
                Text(title)
                Text(purpose).font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if s.permissions?[key] == true {
                Label("Allowed", systemImage: "checkmark.circle.fill").foregroundStyle(.green)
            } else {
                Button("Ask macOS") { agent.act(["action": "ask_permissions", "which": key]) }
                Button("Open Settings") { agent.act(["action": "permission", "which": key]) }
            }
        }
    }

    @ViewBuilder private func access(_ s: AgentState) -> some View {
        Section("Asking you") {
                            Picker("Before an agent acts", selection: Binding(get: { s.mode }, set: { agent.act(["action": "mode", "mode": $0]) })) {
                                Text("Ask me (Allow once / Allow \(s.session_min) min)").tag("ask"); Text("Don't ask (a notification for each command)").tag("auto")
                            }.pickerStyle(.radioGroup)
                            Picker("“Allow … min” lasts", selection: Binding(get: { s.session_min }, set: { agent.act(["action": "session", "minutes": $0]) })) {
                                ForEach([5, 10, 15, 30, 60, 120, 240, 480], id: \.self) { Text("\($0) min").tag($0) }
                            }
                            if !s.sessions.isEmpty {
                                HStack { Text("Allowed now: " + s.sessions.map { "\($0.key) (\(($0.value + 59) / 60) min)" }.joined(separator: ", ")); Spacer()
                                    Button("Ask again") { agent.act(["action": "stop_sessions"]) } }
                            }
                            Toggle("Show notifications of what agents do", isOn: Binding(get: { s.notify ?? true },
                                set: { agent.act(["action": "notifications", "enabled": $0]) }))
                            Text("Stop an agent at once: move the mouse to the top-left corner of the screen.").foregroundStyle(.secondary).font(.callout)
                        }
        Section("Folders agents may read and write") {
                            ForEach(s.folders, id: \.self) { f in
                                HStack { Text(f).font(.system(.body, design: .monospaced)); Spacer()
                                    if s.folders.count > 1 { Button("Remove") { agent.act(["action": "remove_folder", "path": f]) } } }
                            }
                            Button("Add a folder…") { agent.addFolder() }
                        }
    }

    @ViewBuilder private func history(_ s: AgentState) -> some View {
        Section("Recent actions") {
                            if s.log.isEmpty { Text("Nothing yet.").foregroundStyle(.secondary) }
                            ForEach(s.log.prefix(20)) { x in
                                HStack(alignment: .top) {
                                    Text(Date(timeIntervalSince1970: x.t), style: .time).foregroundStyle(.secondary).frame(width: 70, alignment: .leading)
                                    VStack(alignment: .leading) { Text("\(x.who ?? "") · \(x.what ?? "")"); if let e = x.error { Text(e).foregroundStyle(.secondary).font(.caption) } }
                                    Spacer(); Text(x.status ?? "").foregroundStyle(x.status == "done" ? .green : x.status == "denied" ? .orange : .red)
                                }
                            }
                        }
    }
}

struct MenuContent: View {
    @ObservedObject var agent: Agent
    @Environment(\.openWindow) private var openWindow
    var body: some View {
        if let s = agent.state {
            Text("\(s.name ?? "This Mac") · \(!s.paired ? "not paired" : s.paused ? "paused" : s.status)")
            if s.paired { Button(s.paused ? "Resume" : "Pause") { agent.act(["action": s.paused ? "resume" : "pause"]) } }
        } else { Text("Starting…") }
        Button("Open Chat") { NSApp.activate(ignoringOtherApps: true); openWindow(id: "chat") }.keyboardShortcut("1")
        Button("Settings…") { agent.showSettings() }.keyboardShortcut(",")
        Divider()
        Button("Quit Palverse Agent") { agent.quit() }.keyboardShortcut("q")
    }
}

enum MenuIcon {  // the Palverse robot (MenuIcon.png, a template image: macOS colours it); dimmed when not working
    static let on = make(1), off = make(0.4)
    static func make(_ alpha: CGFloat) -> NSImage {
        guard let src = Bundle.main.image(forResource: "MenuIcon") else { return NSImage(systemSymbolName: "desktopcomputer", accessibilityDescription: nil)! }
        let img = NSImage(size: src.size, flipped: false) { r in src.draw(in: r, from: .zero, operation: .sourceOver, fraction: alpha); return true }
        img.isTemplate = true; img.accessibilityDescription = "Palverse Agent"
        return img
    }
}

@main
struct PalverseAgentApp: App {
    @StateObject private var agent = Agent()
    @StateObject private var chat = ChatStore()
    var body: some Scene {
        Window("Palverse Agent — Chats", id: "chat") {
            ChatView(chat: chat, agent: agent)
                .onAppear { agent.refresh() }
                .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
                    agent.refresh()
                }
        }
            .defaultSize(width: 1080, height: 680)
        MenuBarExtra {
            MenuContent(agent: agent)
        } label: {
            Image(nsImage: agent.state?.status == "online" && agent.state?.paused == false ? MenuIcon.on : MenuIcon.off)
        }
    }
}
