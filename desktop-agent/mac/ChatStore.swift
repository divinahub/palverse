import SwiftUI
import AppKit
import Security

struct ChatLogin: Codable {
    let server: String
    let token: String?
    let cookie: String?
    let workspace: String?
}

protocol ChatVault {
    func read() throws -> ChatLogin?
    func save(_ login: ChatLogin?) throws
}

struct KeychainChatVault: ChatVault {
    var service = "io.palverse.agent.chat"
    private var key: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: "workspace-session"]
    }

    private func check(_ status: OSStatus) throws {
        if status != errSecSuccess {
            throw NSError(domain: NSOSStatusErrorDomain, code: Int(status))
        }
    }

    func read() throws -> ChatLogin? {
        var query = key
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        let status = SecItemCopyMatching(query as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        try check(status)
        return try JSONDecoder().decode(ChatLogin.self, from: result as? Data ?? Data())
    }

    func save(_ login: ChatLogin?) throws {
        guard let login else {
            let status = SecItemDelete(key as CFDictionary)
            if status != errSecItemNotFound { try check(status) }
            return
        }
        let value = [kSecValueData as String: try JSONEncoder().encode(login)]
        let status = SecItemUpdate(key as CFDictionary, value as CFDictionary)
        if status == errSecItemNotFound {
            var item = key
            item[kSecValueData as String] = value[kSecValueData as String]
            item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
            try check(SecItemAdd(item as CFDictionary, nil))
        } else { try check(status) }
    }
}



struct ChatBot: Decodable, Identifiable {
    let staff, name: String
    let role, brain, model: String?
    var id: String { staff }
}
extension KeyedDecodingContainer {
    // One odd field never hides the whole conversation.
    func lenient<T: Decodable>(_ key: Key) -> T? { (try? decodeIfPresent(T.self, forKey: key)) ?? nil }
}

// A reply's status line, as the web Chat shows it: model │ tokens │ cost │ context │ ✓ time.
struct TurnMeta: Decodable, Equatable {
    var model: String?
    var input, output, cost, context, window, ms: Double?
    var ok: Bool?
    enum CodingKeys: String, CodingKey { case model, input = "in", output = "out", cost, context, window, ms, ok }
    init(model: String? = nil) { self.model = model }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        model = c.lenient(.model); input = c.lenient(.input); output = c.lenient(.output); cost = c.lenient(.cost)
        context = c.lenient(.context); window = c.lenient(.window); ms = c.lenient(.ms); ok = c.lenient(.ok)
    }
}

struct ChatEntry: Decodable, Equatable {
    let r: String
    let t, fid, name, by: String?
    let ts: Double
    let m: TurnMeta?
    enum CodingKeys: String, CodingKey { case r, t, fid, name, by, ts, m }
    init(r: String, t: String? = nil, fid: String? = nil, name: String? = nil, by: String? = nil, ts: Double = 0, m: TurnMeta? = nil) {
        self.r = r; self.t = t; self.fid = fid; self.name = name; self.by = by; self.ts = ts; self.m = m
    }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        r = c.lenient(.r) ?? "out"; t = c.lenient(.t); fid = c.lenient(.fid); name = c.lenient(.name); by = c.lenient(.by)
        ts = c.lenient(.ts) ?? 0; m = c.lenient(.m)
    }
    var isImage: Bool { fid != nil && (name ?? "").range(of: #"\.(png|jpe?g|gif|webp)$"#, options: [.regularExpression, .caseInsensitive]) != nil }
}
struct Conversation: Decodable {
    let log: [ChatEntry]
    let busy: Bool
    let session: String?  // its agent-host session: the steps shown under Progress
}

// One step of the agent-host session (Sessions' events): prompt, text, thinking, tool, tool_result, result.
struct SessionEvent: Decodable, Equatable {
    let kind: String
    let text, name, desc, input, id, show, who: String?
    let error: Bool
    let ts: Double?
    let turn: Int?
    enum CodingKeys: String, CodingKey { case kind, text, name, desc, input, id, show, who, error, ts, turn }
    init(kind: String, text: String? = nil, name: String? = nil, desc: String? = nil, input: String? = nil, id: String? = nil,
         show: String? = nil, who: String? = nil, error: Bool = false, ts: Double? = nil, turn: Int? = nil) {
        self.kind = kind; self.text = text; self.name = name; self.desc = desc; self.input = input; self.id = id
        self.show = show; self.who = who; self.error = error; self.ts = ts; self.turn = turn
    }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        kind = c.lenient(.kind) ?? ""; text = c.lenient(.text); name = c.lenient(.name); desc = c.lenient(.desc)
        input = c.lenient(.input); id = c.lenient(.id); show = c.lenient(.show); who = c.lenient(.who)
        error = c.lenient(.error) ?? false; ts = c.lenient(.ts); turn = c.lenient(.turn)
    }
}

// One question and its answer, with the steps in between (frontend/src/chat-progress.mjs and agentchat.js byTurn).
struct ChatTurn: Identifiable, Equatable {
    let id: String
    let prompt: SessionEvent?
    let progress: [SessionEvent]
    let answer: String
    let failed: Bool
    let live: Bool
    let notes: [ChatEntry]  // the chat log's files, notices and errors of this turn
    var steps: Int { let n = progress.filter { $0.kind != "tool_result" }.count; return n > 0 ? n : progress.count }
}

enum ChatLayout {
    // With steps: the log's earlier items, then each turn. Without: the log as it is.
    static func build(log: [ChatEntry], events: [SessionEvent], busy: Bool, key: String) -> (before: [ChatEntry], turns: [ChatTurn]) {
        guard !events.isEmpty else { return (log, []) }
        let extra = log.filter { $0.r == "file" || ($0.r == "out" && $0.m == nil) || $0.r == "error" }
        var chunks: [(ts: Double, events: [SessionEvent])] = []
        for e in events {
            if e.kind == "prompt" || chunks.isEmpty { chunks.append((e.kind == "prompt" ? (e.ts ?? 0) * 1000 : 0, [])) }
            chunks[chunks.count - 1].events.append(e)
        }
        let before = extra.filter { $0.ts < chunks[0].ts }
        var turns: [ChatTurn] = []
        for (i, chunk) in chunks.enumerated() {
            let next = i + 1 < chunks.count ? chunks[i + 1].ts : .infinity
            let live = i == chunks.count - 1 && busy
            let prompt = chunk.events.first { $0.kind == "prompt" }
            let result = chunk.events.last { $0.kind == "result" }
            let lastText = chunk.events.lastIndex { $0.kind == "text" }
            var answer = result?.text ?? ""
            if answer.isEmpty, !live, result?.error != true, let lastText { answer = chunk.events[lastText].text ?? "" }
            let trimmed = answer.trimmingCharacters(in: .whitespacesAndNewlines)
            var progress: [SessionEvent] = []
            for (j, e) in chunk.events.enumerated() where e.kind != "prompt" && e.kind != "result" {
                if j == lastText, !trimmed.isEmpty, (e.text ?? "").trimmingCharacters(in: .whitespacesAndNewlines) == trimmed { continue }
                // Deliberation shows as a status, never the reasoning itself.
                progress.append(e.kind == "thinking" ? SessionEvent(kind: "text", text: "Planning the next step") : e)
            }
            turns.append(ChatTurn(id: key + "/" + String(prompt?.turn ?? i), prompt: prompt, progress: progress, answer: answer,
                                  failed: result?.error == true, live: live, notes: extra.filter { $0.ts >= chunk.ts && $0.ts < next }))
        }
        return (before, turns)
    }

    enum Tone { case plain, ok, busy, bad, warn }
    static func kfmt(_ n: Double) -> String {
        func short(_ v: Double, whole: Bool) -> String { whole ? String(Int(v.rounded())) : String(format: "%g", (v * 10).rounded() / 10) }
        return n >= 1e6 ? short(n / 1e6, whole: n >= 1e7) + "m" : n >= 1e3 ? short(n / 1e3, whole: n >= 1e4) + "k" : String(Int(n))
    }
    static func cfmt(_ usd: Double) -> String {
        "$" + (usd >= 1 ? String(format: "%.2f", usd) : usd >= 0.01 ? String(format: "%.3f", usd) : usd > 0 ? String(format: "%.4f", usd) : "0")
    }
    static func dfmt(_ ms: Double) -> String {
        ms < 1000 ? "\(Int(ms))ms" : ms < 60000 ? "\(Int((ms / 1000).rounded()))s"
            : "\(Int(ms / 60000))m \(Int((ms.truncatingRemainder(dividingBy: 60000) / 1000).rounded()))s"
    }
    // frontend/src/turnstatus.mjs statusParts. state false: one reply's line (no ready / thinking).
    static func status(_ m: TurnMeta, busy: Bool, state: Bool = true) -> [(text: String, tone: Tone)] {
        var out: [(text: String, tone: Tone)] = state ? [busy ? ("● thinking", .busy) : ("– ready", .ok)] : []
        if let model = m.model, !model.isEmpty { out.append((model, .plain)) }
        if m.input != nil || m.output != nil { out.append(("\(kfmt(m.input ?? 0)) in · \(kfmt(m.output ?? 0)) out", .plain)) }
        if let cost = m.cost { out.append((cfmt(cost), .plain)) }
        if let window = m.window, window > 0, let context = m.context {
            let pct = min(100, Int((context / window * 100).rounded())), full = Int((Double(pct) / 10).rounded())
            out.append(("[\(String(repeating: "▓", count: full))\(String(repeating: "░", count: 10 - full))] \(pct)% \(kfmt(context))/\(kfmt(window))",
                        pct >= 80 ? .warn : .plain))
        } else if let context = m.context { out.append(("context \(kfmt(context))", .plain)) }
        if !busy {
            if let ms = m.ms { out.append(m.ok == false ? ("✗ \(dfmt(ms))", .bad) : ("✓ \(dfmt(ms))", .ok)) }
            else if let ok = m.ok { out.append(ok ? ("✓ done", .ok) : ("✗ failed", .bad)) }
        }
        return out
    }
}

// The web Chat's Markdown, as blocks: paragraphs, headings, lists, code and tables (inline styles stay Markdown for Text).
enum ChatMarkdown: Equatable {
    case paragraph(String), heading(String), list([String], ordered: Bool), code(String), table([[String]])

    static func blocks(_ text: String) -> [ChatMarkdown] {
        var out: [ChatMarkdown] = [], para: [String] = [], items: [String] = [], ordered = false, rows: [[String]] = []
        var code: [String]? = nil
        func flush() {
            if !para.isEmpty { out.append(.paragraph(para.joined(separator: "\n"))); para = [] }
            if !items.isEmpty { out.append(.list(items, ordered: ordered)); items = [] }
            if !rows.isEmpty { out.append(.table(rows)); rows = [] }
        }
        for line in text.replacingOccurrences(of: "\r\n", with: "\n").components(separatedBy: "\n") {
            let s = line.trimmingCharacters(in: .whitespaces)
            if var block = code {
                if s.hasPrefix("```") { out.append(.code(block.joined(separator: "\n"))); code = nil }
                else { block.append(line); code = block }
                continue
            }
            if s.hasPrefix("```") { flush(); code = []; continue }
            if s.isEmpty { flush(); continue }
            if let r = s.range(of: #"^#{1,6}\s+"#, options: .regularExpression) { flush(); out.append(.heading(String(s[r.upperBound...]))); continue }
            if s.hasPrefix("|") {
                if rows.isEmpty { flush() }
                if s.range(of: #"^\|[\s:|-]+$"#, options: .regularExpression) == nil {  // not the |---|---| line
                    rows.append(s.trimmingCharacters(in: CharacterSet(charactersIn: "|")).components(separatedBy: "|")
                        .map { $0.trimmingCharacters(in: .whitespaces) })
                }
                continue
            }
            if let r = s.range(of: #"^([-*+]|\d+[.)])\s+"#, options: .regularExpression) {
                let isOrdered = s.first?.isNumber == true
                if !para.isEmpty || !rows.isEmpty || (!items.isEmpty && isOrdered != ordered) { flush() }
                ordered = isOrdered; items.append(String(s[r.upperBound...])); continue
            }
            if !items.isEmpty || !rows.isEmpty { flush() }
            para.append(line)
        }
        if let code { out.append(.code(code.joined(separator: "\n"))) }
        flush()
        return out
    }
}
struct ChatAccount: Decodable {
    struct Workspace: Decodable, Identifiable {
        let id: String
        let name: String?
    }
    let email: String
    let tenant: Workspace
    let tenants: [Workspace]
}

// Keep workspace cookies separate from computer pairing. Never forward a password on redirect.
private final class DirectRequests: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}

@MainActor
final class ChatStore: ObservableObject {
    @Published var account: ChatAccount?
    @Published var bots: [ChatBot] = []
    @Published var selected = ""
    @Published var thread: Conversation?
    @Published var drafts: [String:String] = [:]
    @Published var working = false
    @Published var error = ""
    @Published var connection = ""
    private let vault: ChatVault
    private var token: String?
    private var restored = false
    @Published var restoring = false
    @Published var retryRestore = false
    @Published var storageWarning = ""
    @Published var steps: [SessionEvent] = []  // the chat's session steps (Progress), as the web Chat shows them
    @Published var images: [String: NSImage] = [:]  // pictures the agent sent (screenshots), shown in the chat
    private var stepsSession: String?
    private var stepsNext = 0
    private var loadingImages: Set<String> = []
    private var sentAt = Date.distantPast
    init(vault: ChatVault = KeychainChatVault()) { self.vault = vault }

    // Send becomes Stop while the agent works on this chat.
    var busy: Bool { thread?.busy == true }
    var layout: (before: [ChatEntry], turns: [ChatTurn]) {
        ChatLayout.build(log: thread?.log ?? [], events: steps, busy: busy, key: selected + "/" + (stepsSession ?? ""))
    }
    // The bottom status line: the latest reply's, with the agent's model until it has one.
    func meta(_ bot: ChatBot) -> TurnMeta {
        var m = thread?.log.last { $0.m != nil }?.m ?? TurnMeta()
        if (m.model ?? "").isEmpty { m.model = bot.model ?? bot.brain }
        return m
    }

    private var version = 0
    private var base = URL(string: "https://palverse.io")!
    private var session = ChatStore.newSession()
    private static func newSession() -> URLSession {
        let config = URLSessionConfiguration.ephemeral
        config.urlCache = nil
        config.timeoutIntervalForRequest = 25
        return URLSession(configuration: config, delegate: DirectRequests(), delegateQueue: nil)
    }

    private func clearLogin() {
        token = nil
        retryRestore = false
        storageWarning = ""
        do { try vault.save(nil) }
        catch { storageWarning = "Could not remove the saved login from Keychain. Unlock it and try again." }
        session.invalidateAndCancel()
        session = Self.newSession()
        account = nil
        reset()
    }

    func signOut() async {
        let revoke = token != nil
        var req = URLRequest(url: base.appendingPathComponent("api/auth/chat/logout"))
        req.httpMethod = "POST"
        req.timeoutInterval = 8
        if let token { req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        clearLogin()
        if revoke {
            let client = Self.newSession()
            defer { client.finishTasksAndInvalidate() }
            let result = try? await client.data(for: req)
            if !(200...299).contains((result?.1 as? HTTPURLResponse)?.statusCode ?? 0) {
                error = "Signed out locally. Could not revoke this session on the server."
            }
        }
    }

    func restore() async {
        guard !restored || retryRestore, !working, account == nil else { return }
        restored = true
        restoring = true
        working = true
        retryRestore = false
        error = ""
        defer { restoring = false; working = false }
        do {
            guard let saved = try vault.read() else { return }
            base = try Self.serverURL(saved.server)
            token = saved.token
            for (name, value) in [("pv_s", saved.cookie), ("pv_t", saved.workspace)] {
                guard let value, let cookie = HTTPCookie(properties: [
                    .originURL: base, .domain: base.host!, .path: "/", .name: name, .value: value
                ]) else { continue }
                session.configuration.httpCookieStorage?.setCookie(cookie)
            }
            try await reload()
        } catch {
            retryRestore = account == nil && !(error is LoginRevoked)
            self.error = error.localizedDescription
        }
    }

    private struct LoginRevoked: LocalizedError {
        var errorDescription: String? { "Session ended. Sign in again." }
    }

    private func remember() {
        let cookies = session.configuration.httpCookieStorage?.cookies(for: base) ?? []
        let cookie = cookies.first { $0.name == "pv_s" }?.value
        guard token != nil || cookie != nil else { return }
        do {
            try vault.save(ChatLogin(server: base.absoluteString, token: token, cookie: token == nil ? cookie : nil,
                                     workspace: account?.tenant.id))
            storageWarning = ""
        } catch { storageWarning = "Could not save this login in Keychain. You may need to sign in again." }
    }

    private func reset() {
        bots = []
        drafts = [:]
        select("")
    }

    func select(_ id: String) {
        version += 1
        selected = id
        thread = nil
        steps = []
        stepsSession = nil
        stepsNext = 0
        images = [:]
        loadingImages = []
        error = ""
        connection = ""
    }

    struct Failure: LocalizedError {
        let errorDescription: String?
        init(_ message: String) { errorDescription = message }
    }

    // signOut false: a refusal does not end the login (a server without that route answers 401 to this app's token).
    private func request(_ path: String, _ method: String = "GET", _ body: [String:Any]? = nil,
                         query: [String:String] = [:], signOut: Bool = true) async throws -> Data {
        var url = base.appendingPathComponent("api/" + path)
        if !query.isEmpty, var parts = URLComponents(url: url, resolvingAgainstBaseURL: false) {
            parts.queryItems = query.sorted { $0.key < $1.key }.map { URLQueryItem(name: $0.key, value: $0.value) }
            url = parts.url ?? url
        }
        var req = URLRequest(url: url)
        req.httpMethod = method
        if let token { req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        if let body {
            req.httpBody = try JSONSerialization.data(withJSONObject: body)
            if path.hasSuffix("/verify") { req.timeoutInterval = 60 }
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let current = session
        let (data, response) = try await current.data(for: req)
        guard current === session else { throw CancellationError() }
        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
        if code == 401 && path != "auth/password" && signOut {
            clearLogin()
            throw LoginRevoked()
        }
        guard (200...299).contains(code) else {
            let info = try? JSONSerialization.jsonObject(with: data) as? [String:Any]
            throw Failure(info?["error"] as? String ?? "Request failed (HTTP \(code)). Check the server address.")
        }
        return data
    }

    func perform(_ action: @escaping () async throws -> Void) {
        guard !working else { return }
        working = true
        version += 1
        error = ""
        Task {
            defer { working = false }
            do { try await action() }
            catch { self.error = error.localizedDescription }
        }
    }

    private static func serverURL(_ server: String) throws -> URL {
        guard let url = URL(string: server), let host = url.host, !host.isEmpty,
              url.user == nil, url.password == nil, url.query == nil, url.fragment == nil,
              url.path.isEmpty || url.path == "/",
              url.scheme == "https" || (url.scheme == "http" && ["localhost","127.0.0.1"].contains(host))
        else { throw Failure("Enter an HTTPS server address or a local server on this Mac.") }
        return url
    }

    func login(_ server: String, _ email: String, _ password: String) async throws {
        let url = try Self.serverURL(server)
        session.invalidateAndCancel()
        session = Self.newSession()
        token = nil
        base = url
        let data = try await request("auth/password", "POST", ["email":email, "password":password, "desktop":"chat"])
        let result = try JSONSerialization.jsonObject(with: data) as? [String:Any]
        token = result?["chat_token"] as? String
        retryRestore = false
        remember()
        try await reload()
    }

    func reload(_ workspace: String? = nil) async throws {
        if let workspace {
            reset()
            _ = try await request("tenant", "POST", ["tenant":workspace])
        }
        struct Directory: Decodable { let agents: [ChatBot] }
        account = try JSONDecoder().decode(ChatAccount.self, from: await request("me"))
        remember()
        bots = try JSONDecoder().decode(Directory.self, from: await request("agentchat")).agents
        if !bots.contains(where: { $0.id == selected }) { select(bots.first?.id ?? "") }
    }

    func poll() async {
        let id = selected
        guard !id.isEmpty else { return }
        while !Task.isCancelled && id == selected {
            let stamp = version
            if !working {
                do {
                    let data = try await request("agentchat/" + id)
                    guard stamp == version, !Task.isCancelled else { continue }
                    let latest = try JSONDecoder().decode(Conversation.self, from: data)
                    await loadSteps(latest.session, stamp: stamp)
                    guard stamp == version, !Task.isCancelled else { continue }
                    thread = latest
                    connection = ""
                } catch {
                    if stamp == version && !Task.isCancelled { connection = error.localizedDescription }
                    if account == nil { self.error = "Session expired. Sign in again." }
                }
            }
            // Just sent, or working: look again soon (the turn may not show as busy yet).
            let quick = thread?.busy == true || Date().timeIntervalSince(sentAt) < 20
            try? await Task.sleep(nanoseconds: quick ? 900_000_000 : 2_000_000_000)
        }
    }

    // The steps since the last look (Sessions' own route, read only). A new conversation has its own session.
    private func loadSteps(_ sid: String?, stamp: Int) async {
        if sid != stepsSession { stepsSession = sid; steps = []; stepsNext = 0 }
        guard let sid else { return }
        struct Page: Decodable { let events: [SessionEvent]?; let next: Int? }
        guard let data = try? await request("sessions/claude/" + sid, query: ["after": String(stepsNext)], signOut: false),
              let page = try? JSONDecoder().decode(Page.self, from: data),
              stamp == version, sid == stepsSession else { return }
        if let events = page.events, !events.isEmpty { steps += events }
        stepsNext = page.next ?? stepsNext
    }

    func send(stop: Bool = false) {
        let id = selected
        let text = drafts[id, default: ""].trimmingCharacters(in: .whitespacesAndNewlines)
        guard !id.isEmpty, stop || (!text.isEmpty && !busy) else { return }
        perform {
            _ = try await self.request("agentchat/" + id + (stop ? "/stop" : ""), "POST", stop ? [:] : ["text":text])
            if !stop { self.drafts[id] = "" }
            self.sentAt = stop ? .distantPast : Date()
            self.version += 1
            self.connection = ""
        }
    }

    // A picture the agent sent, for the chat (the server checks it is an image by its bytes).
    func loadImage(_ fid: String) {
        let id = selected
        guard images[fid] == nil, !loadingImages.contains(fid), !id.isEmpty else { return }
        loadingImages.insert(fid)
        Task {
            let data = try? await request("agentchat/\(id)/file/\(fid)", query: ["inline": "1"], signOut: false)
            guard id == selected else { return }
            if let data, let image = NSImage(data: data) { images[fid] = image }
        }
    }

    func save(_ fid: String, name: String) {
        perform {
            let data = try await self.request("agentchat/\(self.selected)/file/\(fid)")
            let panel = NSSavePanel()
            panel.nameFieldStringValue = (name as NSString).lastPathComponent
            if await panel.begin() == .OK, let url = panel.url { try data.write(to: url, options: .atomic) }
        }
    }
}

struct BrainPool: Decodable {
    struct Brain: Decodable, Identifiable {
        let id, name, type, status: String
        let model, shared_from, computer: String?
        let local: Bool
        let assigned_count: Int
        var provider: String {
            switch type {
            case "claude_code": return "Claude Code"
            case "codex": return "Codex"
            default: return type.uppercased()
            }
        }
    }
    struct Assignment: Decodable {
        struct Wiring: Decodable {
            struct Ref: Decodable { let id: String? }
            let brain: Ref?
        }
        let staff: String
        let wiring: Wiring?
    }
    struct Rotation: Decodable { let enabled: Bool }
    let workspace: String
    let pool: [Brain]
    let staff: [Assignment]
    let rotation: Rotation
    func active(_ id: String) -> String? { staff.first { $0.staff == id }?.wiring?.brain?.id }
}

struct BrainLogin: Decodable {
    let status: String
    let url, code, error: String?
}

extension ChatStore {
    func brainPool() async throws -> BrainPool {
        let result = try JSONDecoder().decode(BrainPool.self, from: await request("wiring"))
        guard result.workspace == account?.tenant.id else { throw Failure("Workspace changed. Refresh your agents.") }
        return result
    }

    func assign(_ brain: BrainPool.Brain?, to staff: String) async throws {
        guard selected == staff, thread?.busy != true else { throw Failure("Wait for the current reply or stop it first.") }
        _ = try await request("wiring/" + staff + "/brain", brain == nil ? "DELETE" : "PUT", brain.map { ["id": $0.id] })
        try await reload()
    }

    func rotation(_ settings: [String:Any]) async throws {
        _ = try await request("wiring/_/brain-rotation", "PUT", settings)
    }

    func manageBrain(_ path: String, _ method: String, _ body: [String:Any] = [:]) async throws -> Data {
        try await request("wiring/_/brain-pool" + path, method, body)
    }

    func brainLogin(_ id: String, method: String, code: String? = nil) async throws -> BrainLogin {
        let result = try await request("wiring/_/brain-pool/" + id + "/browser-login", method, code.map { ["code": $0] })
        return try JSONDecoder().decode(BrainLogin.self, from: result)
    }
}
