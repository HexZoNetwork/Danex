#ifndef FREEZE_GUARD_H
#define FREEZE_GUARD_H

#include <cstdlib>
#include <ctime>
#include <fstream>
#include <string>

// Freeze is a deliberate, short-lived pause on automated enforcement. It is
// read on every guard loop so an operator can stop disk/resource actions while
// investigating without restarting or reconfiguring the daemon.
inline std::string freeze_marker_path() {
    const char* override_path = std::getenv("DANEX_FREEZE_FILE");
    if (override_path != nullptr && *override_path != '\0') {
        return override_path;
    }
    return "/dev/shm/danex/freeze";
}

inline bool freeze_active() {
    std::ifstream marker(freeze_marker_path());
    if (!marker.is_open()) {
        return false;
    }
    long long expiry = 0;
    if (!(marker >> expiry)) {
        return false;
    }
    if (expiry <= 0) {
        return true;
    }
    return expiry > static_cast<long long>(std::time(nullptr));
}

#endif
