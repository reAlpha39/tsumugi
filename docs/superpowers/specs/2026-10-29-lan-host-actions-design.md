# Host actions from the LAN (L1)

**Design Specification**
**Date:** 2026-10-29
**Status:** Done, merged and field-checked on D.C.5, 2026-10-29 (details in the master plan's L1). Direction approved by the owner in chat, 2026-10-29 (option 1 of three: a switch on the host; Launch and Dump by playing stay host-only and show disabled; Let an agent extract works from the LAN; host settings and the token stay host-only).
**Extends:** the v1 spec (`2026-10-21-game-translator-design.md`), section on LAN access. Everything not mentioned here stays as it says.

---

## 1. Intent

The owner works from another device on the LAN, and today nine actions answer 403 "host only" there because `require_host` (`backend/app/core/security.py`) admits only 127.0.0.1 and ::1. The owner wants the LAN device to do what the host does, except what needs someone at the Windows screen.

### 1.1 Goals

1. One switch, "Allow host actions from the LAN", off by default, that the owner turns on at the host.
2. With it on, a LAN session can create a project, change the game paths, install and uninstall the patch, and start Let an agent extract.
3. The screens on a LAN device show what they can do: enabled where the switch allows, disabled with the usual note where it does not.

### 1.2 Non-goals

- Seeing or playing the game from the LAN device (Launch and Dump by playing open the game on the Windows screen).
- A folder picker that browses the host's drives.
- Live update of a LAN page when the switch changes: the page learns it on the next load.

### 1.3 Anti-goals

- A LAN session that can turn the switch on, change host settings or regenerate the token.
- The switch on by default, or turned on by anything but the owner at the host.

## 2. The two checks

The server keeps two dependencies:

| Check | Passes when | Routes |
|---|---|---|
| `require_host` (unchanged) | the request comes from loopback | `POST /launch`, `POST /dump/start`, `POST /dump/finish`, `PUT /settings/host`, `POST /settings/token/regenerate`, the new switch route |
| `require_host_action` (new) | loopback, or the switch is on | `POST /projects`, `PATCH /projects/{slug}/game`, `POST /patch/install`, `POST /patch/uninstall`, `POST /projects/{slug}/extract` |

A refused `require_host_action` answers 403 `host only`, as now.

## 3. The switch

- `Settings.lan_host_actions: bool = False`, saved in `settings.json`, read at start.
- `PUT /api/settings/lan-host-actions` with `{enabled: bool}`, behind `require_host`. It saves the value and replaces `app.state.settings` at once (unlike the other host settings, it needs no restart), under `settings_lock`.
- `GET /api/settings` reports it in `host` as `lan_host_actions` (saved and live are the same for this field).
- Shown only on the host, in Settings › Host and access, as a checkbox with the risk under it in plain words: anyone with the token can then create projects, set the game exe, install files into the game folder and start an agent that may download tools, from another device (extract warning added by the owner, 2026-10-29).

## 4. What the screens know

`GET /api/session` returns `{is_host, host_actions}`, where `host_actions` is true on the host or when the switch is on. The frontend keeps `IsHostContext` (the Windows machine itself) and adds `HostActionsContext`.

| Screen | Uses `host_actions` | Stays on `is_host` |
|---|---|---|
| Projects, New project | the whole form | |
| Settings › Game and scripts, Game | the path fields and Save | |
| Settings › Game and scripts, Get the scripts; and the panel under Import | the panel and Let an agent extract | Dump by playing and Finish dump: shown, disabled on a LAN device, with "Dump by playing works only on the machine that runs the server." |
| Patch | Install, Uninstall | Launch: disabled on a LAN device, with "Launch works only on the machine that runs the server." |
| Settings › Host and access | | all of it, the switch included |

With the switch off, a LAN device shows today's texts, each followed by "Turn on Allow host actions from the LAN in Settings › Host and access on that machine to use it here." (assistant's call: tells the owner where the switch is).

## 5. Done when

1. Tests: each route in section 2 answers 403 from a LAN client with the switch off; each `require_host_action` route passes the check with it on; each `require_host` route still answers 403 with it on; the switch route answers 403 from the LAN; the switch survives a reload of `settings.json` and takes effect without a restart; `/api/session` reports both flags.
2. Frontend tests for each row of the table in section 4, with the switch on and off, on host and LAN.
3. Field check from a LAN device against the Windows server: with the switch off nothing changes; with it on, Install and Uninstall work, the game paths save, Let an agent extract starts, and Launch and Dump by playing are disabled.
