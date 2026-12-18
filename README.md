# AION 2 Remote Play (InputBridge)

**Version 0.2.0** · Windows 10/11 · Manual remote play

InputBridge is a small companion to Parsec for playing AION 2 on your own gaming PC from another Windows computer. Parsec handles the picture and sound. InputBridge sends your real keyboard and mouse actions separately.

The project owner has confirmed that this version works in their setup. Results may vary on other computers.

## How it works

```text
Remote PC                   Gaming PC
---------                   ---------
Parsec   <--- video/audio -- Parsec
Keyboard + mouse
    |                       |
InputBridge Client -------> InputBridge Host
           private network       |
                            FakerInput driver
                                 |
                               AION 2
```

The client reads your actual keyboard and mouse while Parsec is in focus. It sends those actions over an encrypted, paired connection to the gaming PC. FakerInput is a virtual keyboard/mouse driver that receives them on the gaming PC. The host forwards input only when AION 2 is in focus.

There are no macros, auto-play or game file modifications. This tool only relays manual input. It does not replace Parsec.

## What you need

- Two Windows PCs: the **host** (where AION 2 runs) and the **client** (where you play remotely).
- [Parsec](https://parsec.app/downloads) and [Python 3](https://www.python.org/downloads/windows/) on both PCs.
- [FakerInput v0.1.1](https://github.com/Ryochan7/FakerInput/releases/tag/v0.1.1) installed on the host only.
- [ZeroTier](https://www.zerotier.com/download/) on both PCs, joined to the same private network. You can also use a private LAN if both computers are on the same network.

## Installation

Download [the project ZIP](https://github.com/blankode/aion2-remote-play/archive/refs/heads/main.zip) and extract it on both PCs.

### 1. Gaming PC (host)

1. Install FakerInput using the MSI from its linked release.
2. Run `start-host.bat`. The first run automatically creates the Python environment and installs the required packages.
3. Enter the gaming PC's **ZeroTier IPv4 address** when asked. Do not enter the remote PC's IP address.
4. Keep the host window open. It creates a private `pairing.json` file.

### 2. Remote PC (client)

1. Copy only `pairing.json` from the host folder to the extracted folder on the client.
2. Run `start-client.bat`. The first run installs its Python dependencies automatically.
3. Open Parsec and connect to the gaming PC.
4. Launch AION 2 and play normally.

Input forwarding activates automatically if Parsec is in focus on the client and AION 2 is in focus on the host. Press **F12** while Parsec is focused to stop forwarding; restart the client to re-enable it.

## Important

- Keep `pairing.json` and the generated host private key private. Never upload them to GitHub or share them with strangers.
- InputBridge uses TCP port **28760** on your private network. If Windows Firewall prompts, allow only the intended private network. Do not expose the port to the public internet.
- Close other applications using FakerInput to avoid conflicting input. The original host-only InputBridge versions are not needed.
- The keyboard, mouse movement, clicks and scroll are supported. Hardware, keyboard layout, pointer behavior and duplicate input from Parsec may vary.
- This is an independent project, not affiliated with Parsec, ZeroTier, NCSoft or FakerInput. Use it only where permitted; NCSoft approval and compatibility across all configurations are not established.

## Original resources and credits

- [FakerInput by Ryochan7](https://github.com/Ryochan7/FakerInput) — original virtual HID driver; [v0.1.1 release](https://github.com/Ryochan7/FakerInput/releases/tag/v0.1.1).
- [Parsec](https://parsec.app/) — remote video and audio streaming.
- [ZeroTier](https://www.zerotier.com/) — private network connecting the two PCs.
- [Microsoft Windows Raw Input documentation](https://learn.microsoft.com/windows/win32/inputdev/about-raw-input) — keyboard and mouse capture.
- [Python](https://www.python.org/), [hidapi](https://pypi.org/project/hidapi/) and [cryptography](https://cryptography.io/) — runtime, driver communication and certificate generation.
- [Gatherion guide](https://gatherion.nullz.dev/guide) — the original reference that pointed us to FakerInput use with AION 2. Gatherion is not required or integrated into this project.
