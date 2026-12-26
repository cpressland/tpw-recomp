// Theme Park World.app's own program. Nothing of the game is in the app: it
// carries the sources and the tools to build it (app/build-app.sh), builds it
// on this Mac into Application Support from the player's own disc image and
// the 2.0 patch, rebuilds it when an update needs that, and runs it.
//
//   ~/Library/Application Support/Theme Park World/   the game (TPW_HOME: elsewhere)
//   ~/Library/Logs/Theme Park World/                   tpw.log (the game), install.log (the build)
//   (RECOMPLAUNCHER_DATA, or a portable.txt beside the app: both there, Paths)
//
// --install [install.py's arguments] builds it without a window, as the
// AppImage's AppRun does (RecompLauncher's setup step, recomplauncher.json).
// The window shows Play when the game is built, and otherwise builds it,
// downloading the disc image and the patch (or using the player's own). --setup
// builds it again even when it is ready; TPW_ISO and TPW_PATCH give the
// player's own two files and start the build; TPW_BUILD_NOW presses Download
// and Build (for tests), TPW_PLAY_NOW presses Play once it is built.
// Started from a terminal, the game's output stays there and other arguments
// pass to it.
import AppKit
import Sparkle
import SwiftUI

if ProcessInfo.processInfo.environment["TPW_PLAY"] != nil {
    exit(Game.play())
}

// --install [install.py's arguments]: the build without a window (Installer).
if CommandLine.arguments.dropFirst().first == "--install" {
    let extra = Array(CommandLine.arguments.dropFirst(2))
    exit(MainActor.assumeIsolated { Installer.runWithoutWindow(extra) })
}

@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate {
    let installer = Installer()
    var window: NSWindow?
    var updater: SPUStandardUpdaterController?
    var playing = false

    func applicationWillFinishLaunching(_ note: Notification) {
        // Out of the Dock until there is a window to show: while the game
        // plays, its own process is the app the Dock shows.
        NSApp.setActivationPolicy(.accessory)
        NSApp.mainMenu = menu()
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        // Releases name their feed and key (app/release.sh); a local build has none.
        // RecompLauncher (RECOMPLAUNCHER set) installs each release over this
        // app itself, so Sparkle stays off there: two updaters, one app.
        let byLauncher = ProcessInfo.processInfo.environment["RECOMPLAUNCHER"] != nil
        if Bundle.main.object(forInfoDictionaryKey: "SUPublicEDKey") != nil && !byLauncher {
            updater = SPUStandardUpdaterController(startingUpdater: true, updaterDelegate: nil, userDriverDelegate: nil)
        }
        Installer.clearQuarantine()
        let status = Installer.status()
        let ready = status?.ready ?? Paths.exists(Paths.library)
        // TPW_ISO and TPW_PATCH: the player's own two files, chosen already.
        let env = ProcessInfo.processInfo.environment
        if let iso = env["TPW_ISO"], let patch = env["TPW_PATCH"] {
            installer.iso = URL(fileURLWithPath: iso)
            installer.patch = URL(fileURLWithPath: patch)
            installer.ownFiles = true
        }
        if ready && !CommandLine.arguments.contains("--setup") {
            installer.needsDisc = false
            installer.phase = .ready
        } else {
            installer.needsDisc = status?.needs_disc ?? !Paths.exists(Paths.game)
        }
        installer.onDone = { [weak self] in
            if env["TPW_PLAY_NOW"] != nil { self?.play() } else { self?.window?.makeKeyAndOrderFront(nil) }
        }
        showWindow()
        if installer.phase == .ready {
            if env["TPW_PLAY_NOW"] != nil { play() }        // for tests: as if Play were pressed
        } else if !Installer.hasCompiler() {
            installer.phase = .needTools
        } else if !installer.needsDisc || (installer.ownFiles && installer.iso != nil && installer.patch != nil)
                    || env["TPW_BUILD_NOW"] != nil {
            installer.start()
        }
        // Sparkle's own check, now, while the window is up: it asks before it installs.
        updater?.updater.checkForUpdatesInBackground()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { !playing }

    func applicationWillTerminate(_ note: Notification) { installer.cancel() }

    // ---- the window ------------------------------------------------------

    func showWindow() {
        NSApp.setActivationPolicy(.regular)
        let w = NSWindow(contentRect: .zero, styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        w.title = Paths.title
        w.contentView = NSHostingView(rootView: SetupView(
            installer: installer,
            play: { [weak self] in self?.play() },
            checkForUpdates: { [weak self] in self?.updater?.checkForUpdates(nil) }))
        w.isReleasedWhenClosed = false
        w.center()
        w.makeKeyAndOrderFront(nil)
        NSApp.activate()
        window = w
    }

    // ---- the game ----------------------------------------------------------

    func play() {
        window?.close()
        window = nil
        NSApp.setActivationPolicy(.accessory)
        playing = true
        do {
            try Game.start { [weak self] status in self?.ended(status) }
        } catch {
            alert("Theme Park World couldn't start", error.localizedDescription, log: false)
            NSApp.terminate(nil)
        }
    }

    func ended(_ status: Int32) {
        let logged = isatty(STDERR_FILENO) == 0
        if Game.crashed(status) {
            alert("Theme Park World quit unexpectedly",
                  "The game's log says where it stopped: it helps to attach it to a bug report.", log: logged)
        } else if Game.unloadable(status) {
            alert("Theme Park World couldn't start",
                  "The game built on this Mac could not be loaded. Opening the app with --setup builds it again.",
                  log: logged)
        }
        NSApp.terminate(nil)
    }

    func alert(_ title: String, _ text: String, log: Bool) {
        NSApp.setActivationPolicy(.regular)
        NSApp.activate()
        let a = NSAlert()
        a.messageText = title
        a.informativeText = text
        a.addButton(withTitle: "OK")
        if log { a.addButton(withTitle: "Show Log") }
        if a.runModal() == .alertSecondButtonReturn { NSWorkspace.shared.open(Paths.gameLog) }
    }

    // ---- odds and ends -------------------------------------------------------

    func menu() -> NSMenu {
        let main = NSMenu()
        let app = NSMenu()
        app.addItem(withTitle: "About \(Paths.title)", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        let check = app.addItem(withTitle: "Check for Updates…", action: #selector(checkForUpdates), keyEquivalent: "")
        check.target = self
        app.addItem(.separator())
        app.addItem(withTitle: "Hide \(Paths.title)", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(.separator())
        app.addItem(withTitle: "Quit \(Paths.title)", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        main.addItem(withTitle: "", action: nil, keyEquivalent: "").submenu = app
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        main.addItem(withTitle: "Edit", action: nil, keyEquivalent: "").submenu = edit
        return main
    }

    @objc func checkForUpdates() { updater?.checkForUpdates(nil) }
}

/// TPW_SNAPSHOT=DIR: the setup window in each of its states, as PNGs, for a
/// look without a screen (README: the app).
@MainActor
func snapshots(to dir: URL) {
    try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    func shot(_ name: String, _ set: (Installer) -> Void) {
        let i = Installer()
        set(i)
        let r = ImageRenderer(content: SetupView(installer: i).background(Color(nsColor: .windowBackgroundColor)))
        r.scale = 2
        guard let image = r.cgImage else { return }
        try? NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])?
            .write(to: dir.appendingPathComponent("\(name).png"))
    }
    shot("0-ready") { $0.needsDisc = false; $0.phase = .ready }
    shot("1-download") { $0.phase = .choose }
    shot("1-choose") { $0.phase = .choose; $0.ownFiles = true }
    shot("2-chosen") {
        $0.phase = .choose
        $0.ownFiles = true
        $0.iso = URL(fileURLWithPath: "/Users/me/Downloads/TPWORLD.ISO")
        $0.patch = URL(fileURLWithPath: "/Users/me/Downloads/themeparkworld20patch.zip")
    }
    shot("3-working") {
        $0.phase = .working
        $0.stepIndex = 4; $0.stepCount = 6; $0.step = "Analysing the game"
        $0.started = Date().addingTimeInterval(-143)
        $0.log = ["$ disasm32.py TP.EXE -o functions.json", "cataloguing the functions (a few minutes)..."]
    }
    shot("4-update") {
        $0.needsDisc = false
        $0.phase = .working
        $0.stepIndex = 3; $0.stepCount = 3; $0.step = "Compiling"; $0.fraction = 0.4
        $0.log = ["[61/127] Building C object CMakeFiles/tpw_obj.dir/src/recomp/gen/recomp_0042.c.o"]
    }
    shot("5-failed") {
        $0.phase = .failed("TPWORLD.ISO is not the disc image this needs (MD5 1b2c…, wanted 0a79…); see the README")
    }
    shot("6-tools") { $0.phase = .needTools }
}

let app = NSApplication.shared
if let dir = ProcessInfo.processInfo.environment["TPW_SNAPSHOT"] {
    MainActor.assumeIsolated { snapshots(to: URL(fileURLWithPath: dir)) }
    exit(0)
}
let delegate = MainActor.assumeIsolated { AppDelegate() }
app.delegate = delegate
app.run()
