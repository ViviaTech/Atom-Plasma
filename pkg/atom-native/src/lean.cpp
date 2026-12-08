// Keeps the shell's own process small. Runs once, when plasmashell loads Atom.Native. None of it may reach the
// apps started from the shell: they inherit its environment.
#include <QCoreApplication>

#include <sys/prctl.h>

namespace {

void leanShell()
{
    if (QCoreApplication::applicationName() != QLatin1String("plasmashell")) {
        return;
    }
    // Two allocator arenas for all the shell's threads (glibc makes up to 8 per core, and what is freed stays in
    // the arena it came from; the shell has a render thread per window). glibc fixes this before any code here can
    // run, so it comes in the service's environment (atom/install.py) and goes out of it again now.
    if (qEnvironmentVariableIsSet("ATOM_MALLOC")) {
        qunsetenv("MALLOC_ARENA_MAX");
        qunsetenv("ATOM_MALLOC");
    }
    // No transparent huge pages: with THP "always" a whole 2 MB page stays for a few bytes in use, and khugepaged
    // rebuilds it after the memory was handed back. Forked helpers inherit this; apps started through systemd
    // (everything the launcher, pins and KRunner open) don't. ATOM_KEEP_THP=1 keeps them, to compare.
    if (!qEnvironmentVariableIsSet("ATOM_KEEP_THP")) {
        prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0);
    }
}

}

Q_COREAPP_STARTUP_FUNCTION(leanShell)
