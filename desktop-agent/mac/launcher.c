// Palverse Agent.app's main program: runs the bundled palverse_agent.py with python3 as a CHILD process, so macOS shows
// "Palverse Agent" (this app, the responsible process) in Privacy & Security instead of Terminal or Python.
// Opened with no arguments (double-click, Finder) it runs the agent and opens its settings page ("ui");
// the login service passes "run --no-open". Built by build_app.sh (universal: arm64 + x86_64).
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static pid_t child = 0;

static void forward(int sig) { if (child > 0) kill(child, sig); }

static int usable(const char *p) { struct stat st; return stat(p, &st) == 0 && (st.st_mode & S_IXUSR); }

int main(int argc, char **argv) {
    char exe[PATH_MAX], real[PATH_MAX], script[PATH_MAX];
    uint32_t n = sizeof exe;
    if (_NSGetExecutablePath(exe, &n) != 0 || !realpath(exe, real)) { fprintf(stderr, "Palverse Agent: cannot find itself\n"); return 1; }
    // .../Palverse Agent.app/Contents/MacOS/Palverse Agent -> .../Contents/Resources/palverse_agent.py
    char dir[PATH_MAX]; strncpy(dir, real, sizeof dir - 1); dir[sizeof dir - 1] = 0;
    snprintf(script, sizeof script, "%s/../Resources/palverse_agent.py", dirname(dir));
    const char *pythons[] = {"/Library/Frameworks/Python.framework/Versions/Current/bin/python3", "/opt/homebrew/bin/python3",
                             "/usr/local/bin/python3", "/usr/bin/python3", NULL};
    const char *py = NULL;
    for (int i = 0; pythons[i]; i++) if (usable(pythons[i])) { py = pythons[i]; break; }
    if (!py) {
        system("osascript -e 'display dialog \"Palverse Agent needs Python 3. Install it from python.org, then open Palverse Agent again.\" "
               "with title \"Palverse Agent\" buttons {\"OK\"} default button \"OK\" with icon caution'");
        return 1;
    }
    char *args[64]; int k = 0;
    args[k++] = (char *)py; args[k++] = script;
    if (argc <= 1 || strncmp(argv[1], "-psn", 4) == 0) args[k++] = "ui";  // opened from Finder: run and show the settings page
    else for (int i = 1; i < argc && k < 62; i++) args[k++] = argv[i];
    args[k] = NULL;
    setenv("PALVERSE_AGENT_APP", real, 1);  // the agent knows it runs inside the app (the service then starts the app)
    signal(SIGTERM, forward); signal(SIGINT, forward); signal(SIGHUP, forward);
    if (posix_spawn(&child, py, NULL, NULL, args, environ) != 0) { perror("Palverse Agent: python3"); return 1; }
    int status = 0;
    while (waitpid(child, &status, 0) < 0) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
