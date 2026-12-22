// Run with python3 tests/chat_smoke.py from desktop-agent/mac.
import Foundation

@main
struct ChatSmoke {
    @MainActor static func main() async throws {
        let vault = KeychainChatVault(service: "io.palverse.agent.tests." + UUID().uuidString)
        defer { try? vault.save(nil) }
        let store = ChatStore(vault: vault)
        try await store.login(CommandLine.arguments[1], "test@example.org", "test")
        precondition(store.selected == "mia", store.error)
        let pool = try await store.brainPool()
        precondition(pool.active("mia") == nil && pool.pool.count == 1)
        try await store.assign(pool.pool[0], to: "mia")
        precondition(store.bots.first?.brain == "Work")
        try await store.rotation(["enabled":true, "order":["brain_1"]])
        store.drafts["mia"] = "Hello"
        store.send()
        while store.working { try await Task.sleep(nanoseconds: 10_000_000) }
        precondition(store.drafts["mia"] == "", store.error)
        let poll = Task { await store.poll() }
        for _ in 0..<100 {
            if store.thread != nil { break }
            try await Task.sleep(nanoseconds: 20_000_000)
        }
        poll.cancel()
        await poll.value
        precondition(store.thread?.log.last?.t == "Hi" && store.thread?.busy == true, store.connection)
        precondition(store.busy && store.thread?.log.first?.by == "Ada")
        store.drafts["mia"] = "not while busy"
        store.send()  // Send is Stop while the agent works: nothing is sent
        precondition(!store.working && store.drafts["mia"] == "not while busy")
        store.drafts["mia"] = ""
        if CommandLine.arguments.count > 2 {  // a server without the steps route: no Progress, and still signed in
            precondition(store.steps.isEmpty && store.account != nil, "a 401 on the steps signed the app out")
        } else {
            precondition(store.steps.count == 6, "steps: \(store.steps.count)")
            let layout = store.layout
            precondition(layout.before.isEmpty && layout.turns.count == 1)
            let turn = layout.turns[0]
            precondition(turn.prompt?.who == "Ada" && turn.answer == "Hi" && turn.live && !turn.failed)
            precondition(turn.progress.map(\.kind) == ["tool", "tool_result", "text"] && turn.steps == 2, "\(turn.progress)")
            precondition(turn.progress[2].text == "Planning the next step")  // never the reasoning itself
        }
        store.send(stop: true)
        while store.working { try await Task.sleep(nanoseconds: 10_000_000) }
        precondition(store.error.isEmpty, store.error)
        store.drafts["mia"] = "draft"
        store.select("ben")
        precondition(store.thread == nil && store.drafts["mia"] == "draft")
        let saved = try vault.read()
        precondition(saved?.workspace == "local")
        let reopened = ChatStore(vault: vault)
        await reopened.restore()
        precondition(reopened.selected == "mia", reopened.error)
        await store.signOut()
        precondition(store.error.isEmpty, store.error)
        let after = try vault.read()
        precondition(after == nil)
        let signedOut = ChatStore(vault: vault)
        await signedOut.restore()
        precondition(signedOut.account == nil)
        precondition(store.account == nil && store.drafts.isEmpty && store.bots.isEmpty)
        layoutChecks()
        print("Mac chat smoke test passed")
    }

    // The web Chat's rules, without a server: turns, notes, Markdown blocks, the status line.
    static func layoutChecks() {
        let log = [ChatEntry(r: "out", t: "Automation note", ts: 500), ChatEntry(r: "file", fid: "af_1", name: "shot.PNG", ts: 2500),
                   ChatEntry(r: "out", t: "reply", ts: 2600, m: TurnMeta(model: "m"))]
        let events = [SessionEvent(kind: "prompt", text: "one", ts: 1, turn: 1), SessionEvent(kind: "text", text: "Done one"),
                      SessionEvent(kind: "prompt", text: "two", ts: 3, turn: 2), SessionEvent(kind: "result", text: "It broke", error: true)]
        let l = ChatLayout.build(log: log, events: events, busy: false, key: "k")
        precondition(l.before.map { $0.t } == ["Automation note"] && l.turns.count == 2)
        precondition(l.turns[0].answer == "Done one" && l.turns[0].progress.isEmpty && l.turns[0].notes.first?.isImage == true)
        precondition(l.turns[1].failed && l.turns[1].answer == "It broke" && l.turns[1].notes.isEmpty && !l.turns[1].live)
        precondition(ChatLayout.build(log: log, events: [], busy: true, key: "k").before == log)  // no steps: the log as it is
        let md = ChatMarkdown.blocks("# Title\nSome **bold**\ntext\n\n- a\n- b\n1. one\n```\ncode\n```\n| A | B |\n|---|---|\n| 1 | 2 |")
        precondition(md == [.heading("Title"), .paragraph("Some **bold**\ntext"), .list(["a", "b"], ordered: false), .list(["one"], ordered: true),
                            .code("code"), .table([["A", "B"], ["1", "2"]])], "\(md)")
        var m = TurnMeta(model: "claude-opus-5-5"); m.input = 14_100; m.output = 45; m.context = 12_100; m.window = 1_000_000; m.ms = 3000; m.ok = true
        precondition(ChatLayout.status(m, busy: false).map(\.text) == ["– ready", "claude-opus-5-5", "14k in · 45 out", "[░░░░░░░░░░] 1% 12k/1m", "✓ 3s"],
                     "\(ChatLayout.status(m, busy: false).map(\.text))")
        precondition(ChatLayout.status(m, busy: true).map(\.text) == ["● thinking", "claude-opus-5-5", "14k in · 45 out", "[░░░░░░░░░░] 1% 12k/1m"])
    }
}
