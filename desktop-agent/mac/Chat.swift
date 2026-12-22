import SwiftUI

struct ChatView: View {
    @ObservedObject var chat: ChatStore
    @ObservedObject var agent: Agent
    @State private var server = "https://palverse.io"
    @State private var email = ""
    @State private var password = ""
    @State private var poolAgent: ChatBot?
    @State private var search = ""
    @State private var openProgress: Set<String> = []
    @FocusState private var typing: Bool

    var body: some View {
        HStack(spacing: 0) {
            VStack(alignment: .leading, spacing: 16) {
                Label("Palverse", systemImage: "bubble.left.and.bubble.right.fill").font(.title2.bold())
                if let user = chat.account {
                    Menu {
                        Text(user.email)
                        ForEach(user.tenants) { team in
                            Button(team.name ?? team.id) { chat.perform { try await chat.reload(team.id) } }
                        }
                        Divider()
                        Button("Sign Out") { chat.perform { await chat.signOut() }; search = ""; email = "" }
                    } label: { Label(user.tenant.name ?? user.tenant.id, systemImage: "building.2") }
                    TextField("Search agents", text: $search).textFieldStyle(.roundedBorder)
                    HStack {
                        Text("Agents").foregroundStyle(.secondary).bold()
                        Spacer()
                        Button { chat.perform { try await chat.reload() } } label: {
                            Image(systemName: "arrow.clockwise")
                        }.help("Refresh agents")
                    }
                    ScrollView {
                        VStack(spacing: 4) {
                            ForEach(chat.bots.filter { search.isEmpty || ($0.name + " " + ($0.role ?? "")).localizedCaseInsensitiveContains(search) }) { bot in
                                Button { chat.select(bot.id); typing = true } label: {
                                    HStack(spacing: 12) {
                                        avatar(bot)
                                        VStack(alignment: .leading, spacing: 5) {
                                            Text(bot.name).font(.headline)
                                            Text(subtitle(bot)).foregroundStyle(.secondary)
                                        }.lineLimit(1)
                                        Spacer()
                                    }.padding(10).contentShape(Rectangle())
                                    .background(.white.opacity(bot.id == chat.selected ? 0.1 : 0), in: RoundedRectangle(cornerRadius: 10))
                                }
                            }
                        }
                    }
                }
                Spacer(minLength: 0)
                Divider()
                Button { agent.showSettings() } label: {
                    HStack(spacing: 10) {
                        Image(systemName: "desktopcomputer").font(.title2)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(agent.state?.name ?? "This Mac").font(.headline).lineLimit(1)
                            if agent.state == nil && (!agent.statusIssue.isEmpty || !agent.note.isEmpty) {
                                Label("Unavailable", systemImage: "exclamationmark.circle").foregroundStyle(.orange)
                            } else {
                                StatusDot(state: agent.state)
                                if agent.state?.login_service == true {
                                    Text("Background service").font(.caption).foregroundStyle(.secondary)
                                }
                            }
                        }
                        Spacer()
                    }.contentShape(Rectangle())
                }.help(agent.statusIssue.isEmpty ? agent.state?.error ?? "Computer settings" : agent.statusIssue)
                if !agent.duplicateServer.isEmpty {
                    Button { agent.showDuplicate() } label: {
                        Label("Another agent is running…", systemImage: "exclamationmark.triangle")
                            .foregroundStyle(.orange).font(.callout)
                    }.help(agent.duplicateServer)
                }
                if !agent.statusIssue.isEmpty {
                    Text(agent.statusIssue).font(.caption).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                }
                Button { agent.showSettings() } label: { Label("Settings…", systemImage: "gearshape") }
                    .keyboardShortcut(",")
            }.buttonStyle(.plain).disabled(chat.working && chat.account != nil)
                .padding(18).frame(width: 246).frame(maxHeight: .infinity).background(Color(white: 0.075))
            Divider()
            VStack(spacing: 14) {
                if chat.account == nil {
                    Spacer()
                    if chat.restoring {
                        ProgressView("Opening chats…")
                    } else if chat.retryRestore {
                        Button("Retry Sign In") { Task { await chat.restore() } }
                        Button("Sign Out") { chat.perform { await chat.signOut() } }
                    } else {
                        loginForm
                    }
                } else if let bot = chat.bots.first(where: { $0.id == chat.selected }) {
                    HStack {
                        avatar(bot)
                        Text(bot.name).font(.title2.bold())
                        Spacer()
                        Button { poolAgent = bot } label: {
                            HStack(spacing: 7) {
                                Image(systemName: "brain.head.profile").foregroundStyle(.orange)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(bot.brain ?? bot.model ?? "Choose Brain").fontWeight(.medium)
                                    if let model = bot.model, model != bot.brain {
                                        Text(model).font(.caption).foregroundStyle(.secondary)
                                    }
                                }.lineLimit(1)
                                Image(systemName: "chevron.down").font(.caption)
                            }.padding(.horizontal, 12).padding(.vertical, 7).background(.white.opacity(0.09), in: Capsule())
                        }.buttonStyle(.plain).disabled(chat.working).help("Switch brain or manage the Brain Pool")
                    }
                    Divider()
                    transcript(bot)
                    if bot.brain != nil { StatusLine(parts: ChatLayout.status(chat.meta(bot), busy: chat.busy)) }
                    composer(bot)
                } else {
                    Spacer()
                    Text(chat.working ? "Loading agents…" : "No agents available").font(.title2)
                }
                if chat.selected.isEmpty { Spacer() }
                if !chat.connection.isEmpty { Text(chat.connection).foregroundStyle(.orange) }
                if !chat.storageWarning.isEmpty { Text(chat.storageWarning).foregroundStyle(.orange) }
                if !chat.error.isEmpty { Text(chat.error).foregroundStyle(.red).textSelection(.enabled) }
            }.padding(22).frame(maxWidth: .infinity, maxHeight: .infinity).background(Web.screen)
        }.frame(minWidth: 800, minHeight: 540).preferredColorScheme(.dark)
        .sheet(item: $poolAgent) { bot in BrainPoolView(chat: chat, bot: bot) }
        .onChange(of: chat.account?.tenant.id) { _ in poolAgent = nil }
        .onAppear { Task { await chat.restore() } }
        .task(id: chat.working ? "" : chat.selected) { if !chat.working { await chat.poll() } }
    }

    private var loginForm: some View {
        VStack(spacing: 16) {
            Image(systemName: "bubble.left.and.bubble.right.fill").font(.system(size: 42)).foregroundStyle(.orange)
            Text("Chat with your agents").font(.title.bold())
            Text("Sign in as a workspace owner or admin.").foregroundStyle(.secondary)
            TextField("Palverse server", text: $server)
            TextField("Email", text: $email)
            SecureField("Password", text: $password)
            Button(chat.working ? "Signing in…" : "Sign In") {
                let secret = password
                password = ""
                chat.perform { try await chat.login(server, email, secret) }
            }.keyboardShortcut(.defaultAction).buttonStyle(.borderedProminent)
                .disabled(email.isEmpty || password.isEmpty)
            Text("To pair or manage this Mac, open Settings.").foregroundStyle(.secondary)
        }.disabled(chat.working).controlSize(.large).textFieldStyle(.roundedBorder).frame(width: 330)
    }

    private func subtitle(_ bot: ChatBot) -> String {
        if let role = bot.role, !role.isEmpty { return role }
        return bot.brain ?? "No brain connected"
    }

    private func avatar(_ bot: ChatBot) -> some View {
        let colors: [Color] = [.orange, .blue, .green, .cyan, .pink, .purple]
        let color = colors[(chat.bots.firstIndex { $0.id == bot.id } ?? 0) % colors.count]
        return Text(String(bot.name.prefix(1)).uppercased()).font(.title3.bold())
            .frame(width: 36, height: 36).background(color.gradient, in: Circle())
    }

    // The web Chat (frontend/src/agentchat.js): who speaks over each message, your words in a box, the agent's reply as
    // Markdown, its steps under Progress, pictures it sent shown inline, and each reply's status line.
    @ViewBuilder private func transcript(_ bot: ChatBot) -> some View {
        if let thread = chat.thread {
            if thread.log.isEmpty && chat.steps.isEmpty && !chat.busy {
                Spacer()
                Text("\(bot.name) answers with \(bot.brain ?? "no brain yet"). Send a message or type /help for commands.")
                    .foregroundColor(Web.info).multilineTextAlignment(.center)
                Spacer()
            } else {
                let layout = chat.layout
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 0) {
                            ForEach(Array(layout.before.enumerated()), id: \.offset) { _, item in entry(item, bot) }
                            ForEach(layout.turns) { turn in
                                ChatTurnView(turn: turn, agent: bot.name, me: me, open: open(turn.id))
                                ForEach(Array(turn.notes.enumerated()), id: \.offset) { _, item in entry(item, bot) }
                            }
                            if chat.busy {
                                Who(name: bot.name, agent: true)
                                Text("Thinking…").font(.system(size: 14)).foregroundColor(Web.thinking)
                            }
                            Color.clear.frame(height: 1).id("end")
                        }.padding(.horizontal, 6).padding(.bottom, 8).frame(maxWidth: .infinity, alignment: .leading)
                    }.onAppear { proxy.scrollTo("end") }
                    .onChange(of: thread.log.count + chat.steps.count + (chat.busy ? 1 : 0)) { _ in proxy.scrollTo("end") }
                }
            }
        } else { Spacer(); ProgressView(); Spacer() }
    }

    private var me: String { chat.account.map { String($0.email.split(separator: "@").first ?? "") } ?? "You" }

    private func open(_ key: String) -> Binding<Bool> {
        Binding(get: { openProgress.contains(key) }, set: { if $0 { openProgress.insert(key) } else { openProgress.remove(key) } })
    }

    // One chat-log item (agentchat.js one()): a message, a notice, an error or a file.
    @ViewBuilder private func entry(_ item: ChatEntry, _ bot: ChatBot) -> some View {
        if item.r == "user" {
            Who(name: item.by ?? me, agent: false, time: item.ts / 1000)
            UserBox(text: item.t ?? "")
        } else {
            Who(name: bot.name, agent: true)
            if let fid = item.fid {
                VStack(alignment: .leading, spacing: 4) {
                    if item.isImage {
                        if let image = chat.images[fid] {
                            Image(nsImage: image).resizable().scaledToFit().frame(maxWidth: 640, maxHeight: 420, alignment: .leading)
                                .background(Color.white).clipShape(RoundedRectangle(cornerRadius: 8))
                                .overlay(RoundedRectangle(cornerRadius: 8).stroke(Web.line))
                        } else {
                            ProgressView().controlSize(.small).onAppear { chat.loadImage(fid) }
                        }
                    }
                    Button { chat.save(fid, name: item.name ?? "Download") } label: {
                        Text("📎 ") + Text(item.name ?? "Download").foregroundColor(Web.link).underline()
                    }.buttonStyle(.plain).help("Save this file")
                }.padding(.bottom, 14)
            } else if item.r == "error" {
                Text(verbatim: item.t ?? "").font(.system(size: 14)).foregroundColor(Web.fail).textSelection(.enabled).padding(.bottom, 14)
            } else {
                MarkdownView(text: item.t ?? "")
            }
            if let m = item.m { StatusLine(parts: ChatLayout.status(m, busy: false, state: false), small: true).padding(.bottom, 8) }
        }
    }

    // Send ↵ becomes Stop while the agent works: one click stops the running task.
    private func composer(_ bot: ChatBot) -> some View {
        let busy = chat.busy
        let off = bot.brain == nil || chat.thread == nil
        return HStack(alignment: .bottom, spacing: 10) {
            Text("❯").font(.system(size: 15, weight: .bold, design: .monospaced)).foregroundColor(Web.agent).padding(.bottom, 3)
            TextField(off ? "" : "Message \(bot.name)", text: Binding(
                get: { chat.drafts[bot.id] ?? "" }, set: { chat.drafts[bot.id] = $0 }), axis: .vertical)
                .lineLimit(1...6).textFieldStyle(.plain).font(.system(size: 15, design: .monospaced)).focused($typing)
                .onSubmit { if !busy { chat.send() }; typing = true }
                .disabled(off)
            if busy {
                Button { chat.send(stop: true) } label: {
                    Label("Stop", systemImage: "stop.fill").font(.system(size: 13, weight: .semibold))
                        .padding(.horizontal, 14).padding(.vertical, 7)
                        .foregroundColor(Web.stopText).background(Web.stop, in: RoundedRectangle(cornerRadius: 6))
                }.buttonStyle(.plain).keyboardShortcut(".", modifiers: .command).help("Stop the running task (⌘.)")
                    .disabled(chat.working)
            } else {
                let empty = (chat.drafts[bot.id] ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                Button { chat.send(); typing = true } label: {
                    Text("Send ↵").font(.system(size: 13, weight: .semibold))
                        .padding(.horizontal, 16).padding(.vertical, 7)
                        .foregroundColor(Web.sendText).background(Web.send, in: RoundedRectangle(cornerRadius: 6))
                }.buttonStyle(.plain).help("Send message").disabled(off || empty || chat.working).opacity(off || empty ? 0.5 : 1)
            }
        }.padding(.horizontal, 14).padding(.vertical, 10)
            .background(Color(white: 0.09), in: RoundedRectangle(cornerRadius: 10))
            .overlay(RoundedRectangle(cornerRadius: 10).stroke(Color(white: 0.22)))
    }
}

// The web Chat's colours (agentchat.js css).
enum Web {
    static func hex(_ v: UInt32, _ a: Double = 1) -> Color {
        Color(.sRGB, red: Double(v >> 16 & 0xff) / 255, green: Double(v >> 8 & 0xff) / 255, blue: Double(v & 0xff) / 255, opacity: a)
    }
    static let screen = hex(0x1e1e1e), text = hex(0xe3e7ee), me = hex(0x9fb4d8), agent = hex(0x63d49c)
    static let fail = hex(0xff8585), info = hex(0xaaaaaa), summary = hex(0xaabbd1), thinking = hex(0xf6db70)
    static let link = hex(0x7fb3ff), code = hex(0xffb4a8), line = Color.white.opacity(0.15)
    static let send = hex(0x95e5b6), sendText = hex(0x10291b), stop = hex(0x5a2a2a), stopText = hex(0xffd6d6)
    static func tone(_ t: ChatLayout.Tone) -> Color {
        switch t { case .ok: return hex(0x7fd8a4); case .busy: return thinking; case .bad: return fail; case .warn: return hex(0xffb35c)
        case .plain: return hex(0xb9b9b9) }
    }
}

private struct Who: View {
    let name: String
    let agent: Bool
    var time: Double? = nil
    var body: some View {
        HStack(spacing: 6) {
            Text(name).font(.system(size: 12, weight: .semibold)).foregroundColor(agent ? Web.agent : Web.me)
            if let time, time > 0 {
                Text(Date(timeIntervalSince1970: time), format: .dateTime.hour().minute()).font(.system(size: 11)).foregroundColor(Web.info)
            }
        }.padding(.top, 14).padding(.bottom, 4).padding(.leading, 2)
    }
}

private struct UserBox: View {
    let text: String
    var body: some View {
        Text(verbatim: text).font(.system(size: 14)).foregroundColor(Web.hex(0xeeeeff)).textSelection(.enabled)
            .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 14).padding(.vertical, 10)
            .background(Color.white.opacity(0.07), in: RoundedRectangle(cornerRadius: 12))
            .overlay(RoundedRectangle(cornerRadius: 12).stroke(Color.white.opacity(0.2)))
            .padding(.bottom, 6)
    }
}

// – ready │ model │ 14.1k in · 45 out │ [▓░░░░░░░░░] 1% 12.1k/1m │ ✓ 3s
struct StatusLine: View {
    let parts: [(text: String, tone: ChatLayout.Tone)]
    var small = false
    var body: some View {
        parts.enumerated().reduce(Text("")) { line, part in
            (part.offset == 0 ? line : line + Text(" │ ").foregroundColor(Color(white: small ? 0.29 : 0.33)))
                + Text(part.element.text).foregroundColor(small && part.element.tone == .plain ? Color(white: 0.55) : Web.tone(part.element.tone))
        }
        .font(.system(size: small ? 12 : 12.5, design: .monospaced)).lineLimit(2)
        .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, small ? 0 : 4)
    }
}

// One turn: the question, the agent's steps under Progress (open while you read, kept open across refreshes), its answer.
private struct ChatTurnView: View {
    let turn: ChatTurn
    let agent: String
    let me: String
    @Binding var open: Bool

    var body: some View {
        if let prompt = turn.prompt {
            Who(name: prompt.who ?? me, agent: false, time: prompt.ts)
            UserBox(text: prompt.show ?? prompt.text ?? "")
        }
        Who(name: agent, agent: true)
        if !turn.progress.isEmpty {
            DisclosureGroup(isExpanded: $open) {
                ProgressSteps(events: turn.progress, live: turn.live).padding(.top, 6)
            } label: {
                Text("\(turn.live ? "Working…" : "Progress") · \(turn.steps) step\(turn.steps == 1 ? "" : "s")")
                    .font(.system(size: 13)).foregroundColor(Web.summary)
            }.padding(.vertical, 6)
        } else if turn.live {
            Text("Working…").font(.system(size: 13)).foregroundColor(Web.info).padding(.bottom, 14)
        }
        if !turn.answer.isEmpty {
            if turn.failed {
                Text(verbatim: turn.answer).font(.system(size: 14)).foregroundColor(Web.fail).textSelection(.enabled).padding(.bottom, 14)
            } else { MarkdownView(text: turn.answer) }
        }
    }
}

// Sessions' timeline (remoteagents.js timeline): notes, and each tool call with what went in and came out.
private struct ProgressSteps: View {
    let events: [SessionEvent]
    let live: Bool

    var body: some View {
        let results = Dictionary(events.filter { $0.kind == "tool_result" && $0.id != nil }.map { ($0.id!, $0) }, uniquingKeysWith: { _, b in b })
        let tools = Set(events.compactMap { $0.kind == "tool" ? $0.id : nil })
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(events.enumerated()), id: \.offset) { _, e in
                if e.kind == "text" {
                    row(Color(white: 0.45)) { MarkdownView(text: e.text ?? "", gap: 0) }
                } else if e.kind == "tool" {
                    let result = e.id.flatMap { results[$0] }
                    row(result == nil ? Web.thinking : result!.error ? Web.fail : Web.agent) {
                        VStack(alignment: .leading, spacing: 4) {
                            (Text(e.name ?? "Tool").bold() + Text(" " + (e.desc?.isEmpty == false ? e.desc! : firstLine(e.text))))
                                .font(.system(size: 13)).foregroundColor(Web.text).lineLimit(2)
                            if e.name != "Skill" {
                                IOBox(label: "IN", text: e.input ?? e.text ?? "", error: false)
                                if let result { IOBox(label: "OUT", text: result.text?.isEmpty == false ? result.text! : "(no output)", error: result.error) }
                            }
                        }
                    }
                } else if e.kind == "tool_result", e.id.map({ !tools.contains($0) }) ?? true {
                    row(e.error ? Web.fail : Web.agent) { IOBox(label: "OUT", text: e.text ?? "", error: e.error) }
                }
            }
            if live { row(Web.thinking) { Text("Agent is working…").font(.system(size: 13)).foregroundColor(Web.info) } }
        }.padding(.leading, 4)
    }

    private func firstLine(_ s: String?) -> String { String((s ?? "").split(separator: "\n", maxSplits: 1).first ?? "") }

    private func row<Content: View>(_ dot: Color, @ViewBuilder _ content: () -> Content) -> some View {
        HStack(alignment: .top, spacing: 9) {
            Circle().fill(dot).frame(width: 7, height: 7).padding(.top, 6)
            content()
        }
    }
}

private struct IOBox: View {
    let label: String
    let text: String
    let error: Bool
    var body: some View {
        HStack(alignment: .top, spacing: 8) {
            Text(label).font(.system(size: 10, weight: .semibold)).foregroundColor(Web.info).frame(width: 28, alignment: .leading)
            Text(verbatim: text).font(.system(size: 12, design: .monospaced)).foregroundColor(error ? Web.fail : Color(white: 0.78))
                .lineLimit(8).textSelection(.enabled).frame(maxWidth: .infinity, alignment: .leading)
        }.padding(8).background(Color.white.opacity(0.04), in: RoundedRectangle(cornerRadius: 6))
    }
}

// The web Chat's Markdown: paragraphs, headings, lists, code blocks and tables; bold, code and links inside them.
struct MarkdownView: View {
    let text: String
    var gap: CGFloat = 14
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(ChatMarkdown.blocks(text).enumerated()), id: \.offset) { _, block in view(block) }
        }.font(.system(size: 14)).foregroundColor(Web.text).textSelection(.enabled)
            .frame(maxWidth: .infinity, alignment: .leading).padding(.bottom, gap)
    }

    @ViewBuilder private func view(_ block: ChatMarkdown) -> some View {
        switch block {
        case .paragraph(let s): Text(inline(s)).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
        case .heading(let s): Text(inline(s)).font(.system(size: 14, weight: .bold)).padding(.top, 4)
        case .list(let items, let ordered):
            VStack(alignment: .leading, spacing: 4) {
                ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Text(ordered ? "\(i + 1)." : "•").foregroundColor(Web.info).frame(minWidth: 14, alignment: .trailing)
                        Text(inline(item)).fixedSize(horizontal: false, vertical: true)
                    }
                }
            }.padding(.leading, 6)
        case .code(let s):
            Text(verbatim: s).font(.system(size: 12.5, design: .monospaced)).frame(maxWidth: .infinity, alignment: .leading)
                .padding(10).background(Color.white.opacity(0.06), in: RoundedRectangle(cornerRadius: 6))
        case .table(let rows):
            ScrollView(.horizontal, showsIndicators: false) {
                Grid(alignment: .leading, horizontalSpacing: 0, verticalSpacing: 0) {
                    ForEach(Array(rows.enumerated()), id: \.offset) { r, row in
                        GridRow {
                            ForEach(Array(row.enumerated()), id: \.offset) { _, cell in
                                Text(inline(cell)).font(.system(size: 13, weight: r == 0 ? .semibold : .regular))
                                    .padding(.horizontal, 9).padding(.vertical, 5)
                                    .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
                                    .background(r == 0 ? Color.white.opacity(0.07) : .clear).border(Web.line)
                            }
                        }
                    }
                }
            }
        }
    }

    // **bold**, *italic*, `code` and [links](https://…); code in the web Chat's colour.
    private func inline(_ s: String) -> AttributedString {
        guard var out = try? AttributedString(markdown: s, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)) else {
            return AttributedString(s)
        }
        for run in out.runs where run.inlinePresentationIntent?.contains(.code) == true {
            out[run.range].foregroundColor = Web.code
        }
        for run in out.runs where run.link != nil { out[run.range].foregroundColor = Web.link }
        return out
    }
}

private struct BrainPoolView: View {
    typealias Brain = BrainPool.Brain
    @ObservedObject var chat: ChatStore
    let bot: ChatBot
    @Environment(\.dismiss) private var dismiss
    @State private var directory: BrainPool?
    @State private var pending = false
    @State private var problem = ""
    @State private var editing: Brain?
    @State private var showEditor = false
    @State private var name = ""
    @State private var provider = "codex"
    @State private var confirmation: Brain?
    @State private var deleting = false
    @State private var signing: Brain?
    @State private var login: BrainLogin?
    @State private var code = ""

    private var current: String? { directory?.active(bot.id) }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Brain Pool").font(.title.bold())
                    Text("Choose a brain for \(bot.name) · \(chat.account?.tenant.name ?? "")").foregroundStyle(.secondary)
                }
                Spacer()
                if pending { ProgressView().controlSize(.small) }
                Button { run {} } label: { Image(systemName: "arrow.clockwise") }.help("Refresh pool")
                Button("Add Brain") { edit(nil) }.disabled(directory == nil)
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction)
            }
            Divider()
            if let directory {
                Toggle("Auto-rotate to the next working brain on failure", isOn: Binding(
                    get: { directory.rotation.enabled }, set: { value in run { try await chat.rotation(["enabled":value]) } }
                )).toggleStyle(.switch)
                Text("Rotation and pool edits apply to this workspace. Switching starts fresh sessions for this agent across channels.")
                    .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                if showEditor { editor }
                if let signing { signIn(signing) }
                if directory.pool.isEmpty {
                    Spacer()
                    Text("Add a cloud brain here or a local brain in Settings → Remote Control.")
                        .foregroundStyle(.secondary).frame(maxWidth: .infinity)
                    Spacer()
                } else {
                    ScrollView {
                        LazyVStack(spacing: 8) {
                            ForEach(directory.pool) { brain in row(brain, in: directory.pool) }
                        }
                    }
                }
            } else { Spacer() }
            if !problem.isEmpty { Text(problem).foregroundStyle(.orange).textSelection(.enabled) }
        }
        .padding(22).frame(width: 650, height: 560).preferredColorScheme(.dark)
        .disabled(pending).interactiveDismissDisabled(pending)
        .onAppear { run {} }
        .alert(deleting ? "Delete \(confirmation?.name ?? "brain")?" : "Disconnect \(bot.name)?",
               isPresented: Binding(get: { confirmation != nil }, set: { if !$0 { confirmation = nil } }),
               presenting: confirmation) { brain in
            Button("Cancel", role: .cancel) {}
            Button(deleting ? "Delete" : "Disconnect", role: .destructive) {
                if deleting { change("/" + brain.id, "DELETE") }
                else { run { try await chat.assign(nil, to: bot.id) } }
            }
        } message: { _ in
            Text(deleting ? "This removes the brain and its saved sign-in from the workspace."
                 : "The agent’s sessions will reset. A default local brain may take over.")
        }
    }

    private func row(_ brain: Brain, in pool: [Brain]) -> some View {
        let active = current == brain.id
        let working = brain.status == "working"
        let editable = !brain.local && brain.shared_from == nil
        let index = pool.firstIndex { $0.id == brain.id } ?? 0
        return HStack(spacing: 12) {
            Circle().fill(working ? Color.green : brain.status == "failed" ? .red : .orange).frame(width: 9, height: 9)
            VStack(alignment: .leading, spacing: 4) {
                Text(brain.name).bold()
                Text([brain.provider, brain.model, brain.status.capitalized, brain.computer,
                      brain.shared_from.map { "Shared by " + $0 }].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: " · "))
                    .foregroundStyle(.secondary).font(.callout)
                Text(brain.assigned_count == 1 ? "Assigned to 1 agent" : "Assigned to \(brain.assigned_count) agents").font(.caption).foregroundStyle(.secondary)
            }.lineLimit(2)
            Spacer()
            if active {
                Label("Current", systemImage: "checkmark.circle.fill").foregroundStyle(.orange)
            } else {
                Button("Use for \(bot.name)") {
                    run({ try await chat.assign(brain, to: bot.id); dismiss() }, refresh: false)
                }.disabled(!working || chat.thread?.busy == true)
            }
            Menu {
                if active {
                    Button("Disconnect from \(bot.name)") { deleting = false; confirmation = brain }
                        .disabled(chat.thread?.busy == true)
                }
                if editable {
                    Button("Verify connection") { change("/" + brain.id + "/verify", "POST") }
                    if ["claude_code", "codex"].contains(brain.type) {
                        Button("Sign in…") { run { try await beginLogin(brain) } }
                    }
                    Button("Rename…") { edit(brain) }
                    Button("Delete…", role: .destructive) { deleting = true; confirmation = brain }
                        .disabled(brain.assigned_count > 0)
                } else if brain.local { Text("Manage on the paired computer") }
                else { Text("Managed by the sharing workspace") }
                Divider()
                Button("Move up") { move(pool, index, -1) }.disabled(index == 0)
                Button("Move down") { move(pool, index, 1) }.disabled(index == pool.count - 1)
            } label: { Image(systemName: "ellipsis.circle") }
                .menuStyle(.borderlessButton).fixedSize()
        }.padding(13).background(.white.opacity(active ? 0.11 : 0.055), in: RoundedRectangle(cornerRadius: 12))
    }

    private func move(_ pool: [Brain], _ index: Int, _ delta: Int) {
        var order = pool.map(\.id)
        order.swapAt(index, index + delta)
        run { try await chat.rotation(["order": order]) }
    }

    private func edit(_ brain: Brain?) {
        editing = brain
        name = brain?.name ?? ""
        signing = nil
        showEditor = true
    }

    private var editor: some View {
        HStack {
            if editing == nil {
                Picker("Provider", selection: $provider) {
                    Text("Codex").tag("codex")
                    Text("Claude Code").tag("claude_code")
                }.labelsHidden().frame(width: 130)
            }
            TextField("Brain name", text: $name).textFieldStyle(.roundedBorder)
            Button("Cancel") { showEditor = false }
            Button(editing == nil ? "Add and Sign In" : "Save") {
                run {
                    if let editing {
                        _ = try await chat.manageBrain("/" + editing.id, "PUT", ["name": name])
                        showEditor = false
                        try await chat.reload()
                    } else {
                        struct Created: Decodable { let id: String }
                        let data = try await chat.manageBrain("", "POST", ["type":provider, "name":name, "auth":"login"])
                        showEditor = false
                        let id = try JSONDecoder().decode(Created.self, from: data).id
                        directory = try await chat.brainPool()
                        if let brain = directory?.pool.first(where: { $0.id == id }) { try await beginLogin(brain) }
                    }
                }
            }.disabled(name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
        }
    }

    private func beginLogin(_ brain: Brain) async throws {
        showEditor = false
        code = ""
        signing = brain
        login = nil
        try await updateLogin(brain, "POST")
    }

    private func updateLogin(_ brain: Brain, _ method: String) async throws {
        let result = try await chat.brainLogin(brain.id, method: method, code: method == "PUT" ? code : nil)
        login = result
        if result.status == "failed" { throw ChatStore.Failure(result.error ?? "Sign-in failed.") }
        if result.status == "connected" {
            signing = nil
            login = nil
            code = ""
            _ = try await chat.manageBrain("/" + brain.id + "/verify", "POST")
            try await chat.reload()
            directory = try await chat.brainPool()
        }
    }

    private func signIn(_ brain: Brain) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Sign in to \(brain.name)").bold()
                if let raw = login?.url, let url = URL(string: raw), url.scheme == "https" {
                    Link("Open browser ↗", destination: url)
                }
                if let pin = login?.code { Text(pin).monospaced().textSelection(.enabled) }
                Spacer()
                Button("Check status") { run { try await updateLogin(brain, "GET") } }
                Button("Close") { signing = nil; login = nil; code = "" }
            }
            if login?.status == "starting" {
                Text("Preparing browser sign-in…").foregroundStyle(.secondary)
            } else if brain.type == "claude_code" {
                HStack {
                    SecureField("Paste the code from Claude", text: $code)
                    Button("Submit") { run { try await updateLogin(brain, "PUT") } }.disabled(code.isEmpty)
                }
            } else { Text("Complete sign-in in your browser, then check status.").foregroundStyle(.secondary) }
        }
        .task(id: brain.id) {
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds: 2_500_000_000) } catch { return }
                guard !pending, problem.isEmpty, signing?.id == brain.id, let login,
                      login.status == "starting" || login.status == "waiting" else { continue }
                run({ try await updateLogin(brain, "GET") }, refresh: false)
            }
        }
    }

    private func change(_ path: String, _ method: String) {
        run {
            _ = try await chat.manageBrain(path, method)
            try await chat.reload()
        }
    }

    private func run(_ action: @escaping () async throws -> Void, refresh: Bool = true) {
        guard !pending else { return }
        pending = true
        problem = ""
        Task {
            defer { pending = false }
            do {
                try await action()
                if refresh { directory = try await chat.brainPool() }
            } catch {
                problem = error.localizedDescription
                if let latest = try? await chat.brainPool() { directory = latest }
            }
        }
    }
}
