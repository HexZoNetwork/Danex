CXX = g++
CXXFLAGS = -std=c++11 -O2 -Wall -D_FORTIFY_SOURCE=2 -fstack-protector-strong -fstack-clash-protection -D_GLIBCXX_ASSERTIONS -fPIE -Wformat -Wformat-security -Iinclude
LDFLAGS = -pie -Wl,-z,relro,-z,now -lmysqlclient -lcurl -lpthread -lcrypto -ldl -lm
CARGO ?= cargo
RUST_RATE_DIR = native/challenge_rate
RUST_RATE_LIB = $(RUST_RATE_DIR)/target/release/libchallenge_rate.a
RUST_SCAN_DIR = native/resource_scan
RUST_SCAN_LIB = $(RUST_SCAN_DIR)/target/release/libresource_scan.a
RUST_WINDOW_DIR = native/access_log_window
WINDOW_TARGET = $(BINDIR)/access_log_window
CHALLENGE_LDFLAGS = -pie -Wl,-z,relro,-z,now -lmysqlclient -lcurl -lpthread -lcrypto -lssl -ldl -lm
PREFIX ?= /pteroprotect
PANEL_DIR ?= /var/www/pterodactyl
SYSTEMD_DIR ?= /etc/systemd/system
NGINX_DIR ?= /etc/nginx

SRCDIR = src
INCDIR = include
OBJDIR = obj
BINDIR = .

GUARD_SOURCES = \
	$(SRCDIR)/ai_operator.cpp \
	$(SRCDIR)/config.cpp \
	$(SRCDIR)/db_guard.cpp \
	$(SRCDIR)/disk_protect.cpp \
	$(SRCDIR)/logger.cpp \
	$(SRCDIR)/main.cpp \
	$(SRCDIR)/rate_protect.cpp \
	$(SRCDIR)/resource_monitor.cpp \
	$(SRCDIR)/telegram.cpp \
	$(SRCDIR)/tracking.cpp
GUARD_OBJECTS = $(GUARD_SOURCES:$(SRCDIR)/%.cpp=$(OBJDIR)/%.o)
TARGET = $(BINDIR)/hexgr
CHALLENGE_TARGET = $(BINDIR)/challenge_guard
CHALLENGE_SOURCE = $(SRCDIR)/challenge_guard.cpp
CHALLENGE_OBJECT = $(OBJDIR)/challenge_guard.o

all: $(TARGET) $(CHALLENGE_TARGET) $(WINDOW_TARGET)

$(WINDOW_TARGET): $(RUST_WINDOW_DIR)/Cargo.toml $(RUST_WINDOW_DIR)/src/main.rs
	@mkdir -p $(BINDIR)
	$(CARGO) build --release --manifest-path $(RUST_WINDOW_DIR)/Cargo.toml
	install -m 0755 $(RUST_WINDOW_DIR)/target/release/access_log_window $@

$(TARGET): $(GUARD_OBJECTS) $(RUST_SCAN_LIB)
	@mkdir -p $(BINDIR)
	$(CXX) $(GUARD_OBJECTS) $(RUST_SCAN_LIB) -o $@ $(LDFLAGS)

$(CHALLENGE_TARGET): $(CHALLENGE_OBJECT) $(RUST_RATE_LIB)
	@mkdir -p $(BINDIR)
	$(CXX) $(CHALLENGE_OBJECT) $(RUST_RATE_LIB) -o $@ $(CHALLENGE_LDFLAGS)

$(RUST_RATE_LIB): $(RUST_RATE_DIR)/Cargo.toml $(RUST_RATE_DIR)/src/lib.rs
	$(CARGO) build --release --manifest-path $(RUST_RATE_DIR)/Cargo.toml

$(RUST_SCAN_LIB): $(RUST_SCAN_DIR)/Cargo.toml $(RUST_SCAN_DIR)/src/lib.rs
	$(CARGO) build --release --manifest-path $(RUST_SCAN_DIR)/Cargo.toml

$(OBJDIR)/%.o: $(SRCDIR)/%.cpp $(wildcard $(INCDIR)/*.h)
	@mkdir -p $(OBJDIR)
	$(CXX) $(CXXFLAGS) -c $< -o $@

clean:
	rm -rf $(OBJDIR) $(TARGET) $(CHALLENGE_TARGET) $(WINDOW_TARGET)

install: all
	INSTALL_DIR="$(PREFIX)" PANEL_DIR="$(PANEL_DIR)" SYSTEMD_DIR="$(SYSTEMD_DIR)" NGINX_DIR="$(NGINX_DIR)" bash ./setup.sh

uninstall:
	rm -f /usr/local/bin/hexgr
	rm -f $(PREFIX)/hexgr
	if [ -f $(PREFIX)/config.json ]; then cp -a $(PREFIX)/config.json $(PREFIX)/config.json.uninstall-backup; fi
	rm -f $(SYSTEMD_DIR)/pteroprotect.service

.PHONY: all clean install uninstall
