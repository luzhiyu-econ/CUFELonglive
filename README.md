# CUFE Campus WiFi Auto-Login

[中文文档](README_CN.md)

A deterministic solution to the trivial yet irritatingly persistent problem of Dr.COM ePortal authentication timeouts on CUFE campus network.

## Motivation

The opportunity cost of manually re-authenticating campus network access is non-negligible. For remote server administration, authentication failures constitute a single point of failure with potentially catastrophic consequences (i.e., physical intervention required). This utility minimizes such externalities through automated monitoring and re-authentication.

## Technical Specifications

- **Authentication Protocol**: Dr.COM ePortal Web Portal (HTTP GET-based)
- **Supported Platforms**: macOS (launchd), Linux (systemd)
- **Dependencies**: Python ≥3.7, `requests`
- **Resource Overhead**: Minimal (background daemon, ~15s polling interval)

## Deployment

### Prerequisites

```bash
pip3 install -r requirements.txt
```

### Configuration

```bash
cp config.example.py config.py
```

Edit `config.py` with your credentials:

```python
USERNAME = "your_student_id"
PASSWORD = "your_password"
DRCOM_HOST = "10.13.13.2"  # Adjust if necessary
DRCOM_PORT = 801
```

Alternatively, environment variables `CAMPUS_USERNAME` and `CAMPUS_PASSWORD` are supported.

### Installation

**Automated (Recommended)**:

```bash
chmod +x install.sh
./install.sh
```

The script handles dependency verification, configuration, and system service registration.

**Manual**:

```bash
python3 autologin.py login    # Single authentication attempt
python3 autologin.py status   # Network diagnostics
python3 autologin.py monitor  # Persistent daemon mode
```

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    Monitor Loop                          │
│  ┌──────────┐    ┌──────────┐    ┌──────────────────┐  │
│  │ Internet │───▶│ Offline? │───▶│ Portal Reachable?│  │
│  │  Check   │ No │          │Yes │                  │  │
│  └──────────┘    └──────────┘    └────────┬─────────┘  │
│       │                                    │            │
│       ▼                                    ▼            │
│  ┌──────────┐                      ┌──────────────┐    │
│  │ Heartbeat│                      │  Re-Login    │    │
│  │ (5 min)  │                      │ (Exp. Backoff)│    │
│  └──────────┘                      └──────────────┘    │
└─────────────────────────────────────────────────────────┘
```

**Connectivity Verification**: Multiple endpoints (Xiaomi, Google, Apple, Microsoft, Baidu) are tested. Any single success indicates network availability, ensuring robustness against individual endpoint failures.

**Retry Strategy**: Exponential backoff with jitter, capped at 60 seconds. Maximum 10 consecutive attempts before extended cooldown.

**Heartbeat Mechanism**: Periodic re-authentication requests (default: 300s) prevent session expiration, as Dr.COM permits idempotent login operations.

## Service Management

### macOS

```bash
launchctl list | grep campus                                    # Status
launchctl unload ~/Library/LaunchAgents/com.campus.autologin.plist  # Stop
launchctl load ~/Library/LaunchAgents/com.campus.autologin.plist    # Start
tail -f ~/Library/Logs/campus_autologin.log                     # Logs
```

### Linux

```bash
systemctl --user status campus-autologin   # Status
systemctl --user stop campus-autologin     # Stop
systemctl --user start campus-autologin    # Start
journalctl --user -u campus-autologin -f   # Logs
```

## File Structure

```
.
├── autologin.py         # Core implementation
├── config.example.py    # Configuration template
├── config.py            # Local configuration (git-ignored)
├── requirements.txt     # Python dependencies
├── install.sh           # Cross-platform installation script
├── uninstall.sh         # Removal script
└── README.md
```

## Security Considerations

- `config.py` is excluded from version control via `.gitignore`
- Credentials may alternatively be supplied through environment variables
- Recommended: `chmod 600 config.py`

## Limitations

- Assumes HTTP-based Dr.COM ePortal; HTTPS variants may require modification
- No support for CAPTCHA-protected portals
- IPv6 authentication untested

## License

MIT

---

*"The first rule of optimization is: don't do it. The second rule (for experts only) is: don't do it yet. The third rule is: automate the tedious parts."*
