#!/usr/bin/env python3
"""Set up an Unreal Engine Steam game in a Sikarugir wrapper, with video and
Retina fixes. Needs Sikarugir (brew install --cask Sikarugir-App/sikarugir/sikarugir),
Rosetta 2 and Apple silicon.

    python3 install.py install            # new wrapper, Steam, game, all fixes
    python3 install.py fix WRAPPER.app    # apply the fixes to an existing wrapper

Defaults are for PUKEY GODDESS SHOT TRICK (Steam 4150720); use --appid and
--name for another game.
"""
import argparse
import importlib.util
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

HOME = Path.home()
SIK_SUPPORT = HOME / "Library/Application Support/Sikarugir"
WRAPPERS = HOME / "Applications/Sikarugir"
CACHE = HOME / "Library/Caches/sikarugir-unreal-video-fix"
TEMPLATE_URL = "https://github.com/Sikarugir-App/Template/releases/download/v1.0/"
TEMPLATE_NEWEST = "https://sikarugir-app.github.io/Template/NewestVersion.txt"
ENGINE_URL = "https://github.com/Sikarugir-App/Engines/releases/download/v1.0/"
STEAM_SETUP = "https://cdn.cloudflare.steamstatic.com/client/installer/SteamSetup.exe"
DEFAULT_ENGINE = "WS12WineSikarugir11.0_1"
MIN_TEMPLATE = (1, 0, 29)  # first template with D3DMetal 4.0b3
STEAM_DIR = "drive_c/Program Files (x86)/Steam"
UA = {"User-Agent": "sikarugir-unreal-video-fix"}

_here = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("patch_winegstreamer", _here / "patch_winegstreamer.py")
pw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pw)


def say(msg):
    print(f"==> {msg}", flush=True)


def die(msg):
    sys.exit(f"error: {msg}")


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def pgrep(pattern):
    return subprocess.run(["/usr/bin/pgrep", "-f", pattern], capture_output=True).returncode == 0


# ---------------------------------------------------------------- checks

def check_host():
    if sys.platform != "darwin":
        die("macOS only")
    if os.uname().machine != "arm64":
        die("needs Apple silicon; D3DMetal does not exist on Intel Macs")
    if subprocess.run(["/usr/bin/arch", "-x86_64", "/usr/bin/true"], capture_output=True).returncode != 0:
        die("Rosetta 2 is not installed: softwareupdate --install-rosetta --agree-to-license")
    creator = [Path("/Applications/Sikarugir Creator.app"), HOME / "Applications/Sikarugir Creator.app"]
    if not SIK_SUPPORT.is_dir() and not any(p.exists() for p in creator):
        die("Sikarugir not found. Install it: brew install --cask Sikarugir-App/sikarugir/sikarugir")


# ---------------------------------------------------------------- downloads

def download(url, dest):
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    say(f"downloading {url.rsplit('/', 1)[-1]}")
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA)) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.rename(dest)
    return dest


def vtuple(v):
    return tuple(int(x) for x in v.split("."))


def newest_template():
    v = urllib.request.urlopen(urllib.request.Request(TEMPLATE_NEWEST, headers=UA)).read().decode().strip()
    v = v.removeprefix("Template-")
    if not re.fullmatch(r"\d+(\.\d+)+", v):
        die(f"could not read Sikarugir's newest template version: {v!r}")
    return v


def extract(tar, dest):
    with tarfile.open(tar) as t:
        if sys.version_info >= (3, 12):
            t.extractall(dest, filter="tar")
        else:
            t.extractall(dest)


def get_template(version):
    if vtuple(version) < MIN_TEMPLATE:
        die(f"Template {version} is too old; {'.'.join(map(str, MIN_TEMPLATE))} or newer is needed (D3DMetal 4.0b3)")
    cached = SIK_SUPPORT / "Template" / f"Template-{version}.app"
    if cached.is_dir():
        return cached
    out = CACHE / f"Template-{version}"
    app = out / f"Template-{version}.app"
    if not app.is_dir():
        tar = download(TEMPLATE_URL + f"Template-{version}.tar.xz", CACHE / f"Template-{version}.tar.xz")
        out.mkdir(parents=True, exist_ok=True)
        extract(tar, out)
    if not app.is_dir():
        die(f"{app.name} is missing from the template archive")
    return app


def get_engine(name):
    cached = SIK_SUPPORT / "Engines" / f"{name}.tar.xz"
    if cached.is_file():
        return cached
    return download(ENGINE_URL + f"{name}.tar.xz", CACHE / f"{name}.tar.xz")


# ---------------------------------------------------------------- wrapper

class Wrapper:
    def __init__(self, path):
        self.app = Path(path).expanduser().resolve()
        self.contents = self.app / "Contents"
        self.prefix = self.contents / "SharedSupport/prefix"
        self.steam = self.prefix / STEAM_DIR
        self.launcher = self.contents / "MacOS/launcher"
        self.plist = self.contents / "Info.plist"

    def check(self):
        if not (self.launcher.exists() and self.plist.exists()):
            die(f"not a Sikarugir wrapper: {self.app}")

    def running(self):
        return pgrep(str(self.contents / "SharedSupport"))

    def stop(self):
        if self.running():
            subprocess.run([str(self.launcher), "WSS-wineserverkill"], capture_output=True)
            for _ in range(30):
                if not self.running():
                    break
                time.sleep(1)
        if self.running():
            die("the wrapper did not stop; quit the game and Steam, then try again")

    def set_plist(self, **values):
        with open(self.plist, "rb") as f:
            pl = plistlib.load(f)
        for k, v in values.items():
            old = pl.get(k)
            # Sikarugir keeps its switches as integers (D3DMETAL = 1)
            pl[k] = int(v) if isinstance(v, bool) and isinstance(old, int) and not isinstance(old, bool) else v
        with open(self.plist, "wb") as f:
            plistlib.dump(pl, f)

    def user_dir(self):
        users = self.prefix / "drive_c/users"
        dirs = [d for d in users.iterdir() if d.is_dir() and d.name != "Public" and (d / "AppData").is_dir()]
        if not dirs:
            die("no user folder in the prefix")
        return max(dirs, key=lambda d: d.stat().st_mtime)


def build_wrapper(name, appid, template, engine):
    w = Wrapper(WRAPPERS / f"{name}.app")
    if w.app.exists():
        die(f"{w.app} already exists. For an existing wrapper: python3 install.py fix \"{w.app}\"")
    WRAPPERS.mkdir(parents=True, exist_ok=True)
    say(f"creating wrapper {w.app}")
    run(["/usr/bin/ditto", str(template), str(w.app)])
    with tempfile.TemporaryDirectory(dir=WRAPPERS) as tmp:
        extract(engine, tmp)
        bundle = Path(tmp) / "wswine.bundle"
        if not bundle.is_dir():
            die("wswine.bundle is missing from the engine archive")
        wine = w.contents / "SharedSupport/wine"
        if wine.exists():
            shutil.rmtree(wine)
        shutil.move(str(bundle), wine)
    ident = re.sub(r"[^A-Za-z0-9]", "", name).lower() or "game"
    w.set_plist(**{
        "CFBundleName": name,
        "CFBundleIdentifier": f"com.sikarugir.unreal.{ident}{appid}",
        "D3DMETAL": True,
        "Skip Mono": True,
        "Skip Gecko": True,
        "Program Name and Path": "/Program Files (x86)/Steam/steam.exe",
        "Program Flags": f"-silent -applaunch {appid}",
    })
    say("creating the Wine prefix (1-4 minutes)")
    run([str(w.launcher), "WSS-wineprefixcreate"], capture_output=True)
    if not (w.prefix / "drive_c").is_dir():
        die("could not create the prefix")
    return w


def install_steam(w):
    if (w.steam / "steam.exe").is_file():
        return
    setup = download(STEAM_SETUP, CACHE / "SteamSetup.exe")
    say("installing Steam; if its setup window opens, click Install, and untick 'Run Steam' at the end")
    subprocess.run([str(w.launcher), "WSS-installer", str(setup)], capture_output=True)
    for _ in range(900):
        if (w.steam / "steam.exe").is_file():
            break
        time.sleep(1)
    time.sleep(5)
    w.stop()
    if not (w.steam / "steam.exe").is_file():
        die("Steam could not be installed")


# ---------------------------------------------------------------- fixes

def set_retina(w):
    """HKCU\\Software\\Wine\\Mac Driver\\RetinaMode = "y". The wrapper must be stopped."""
    reg = w.prefix / "user.reg"
    with open(reg, encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    line = '"RetinaMode"="y"\n'
    header = re.search(r"^\[Software\\\\Wine\\\\Mac Driver\][^\n]*\n", text, re.M)
    if header:
        nxt = text.find("\n[", header.end())
        end = len(text) if nxt == -1 else nxt + 1
        body = text[header.end():end]
        if re.search(r'^"RetinaMode"=', body, re.M):
            body = re.sub(r'^"RetinaMode"=[^\n]*\n', line, body, flags=re.M)
        else:
            m = re.match(r"(?:#[^\n]*\n)*", body)
            body = body[:m.end()] + line + body[m.end():]
        text = text[:header.end()] + body + text[end:]
    else:
        text = text.rstrip("\n") + f"\n\n[Software\\\\Wine\\\\Mac Driver] {int(time.time())}\n#time=0\n{line}"
    with open(reg, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
    say("Retina mode on")


def set_vcruntime_overrides(w):
    """Make Wine load the real Microsoft vcruntime DLLs. Wrapper must be stopped.

    The game's launcher (Unreal's BootstrapPackagedGame) checks the file version
    of vcruntime140_1.dll and msvcp140_2.dll. Wine answers with its own builtin
    versions, which fail that check, so it shows the "Microsoft Visual C++
    2015-2022 Redistributable is required" dialog on every launch even though
    the redistributable is installed. Forcing the native DLLs fixes it.
    """
    reg = w.prefix / "user.reg"
    with open(reg, encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    wanted = {"msvcp140_2": "native,builtin", "vcruntime140_1": "native,builtin"}
    header = re.search(r"^\[Software\\\\Wine\\\\DllOverrides\][^\n]*\n", text, re.M)
    if header:
        nxt = text.find("\n[", header.end())
        end = len(text) if nxt == -1 else nxt + 1
        body = text[header.end():end]
        for k, v in wanted.items():
            line = f'"{k}"="{v}"\n'
            if re.search(rf'^"{k}"=', body, re.M):
                body = re.sub(rf'^"{k}"=[^\n]*\n', line, body, flags=re.M)
            else:
                m = re.match(r"(?:#[^\n]*\n)*", body)
                body = body[:m.end()] + line + body[m.end():]
        text = text[:header.end()] + body + text[end:]
    else:
        entries = "".join(f'"{k}"="{v}"\n' for k, v in wanted.items())
        text = text.rstrip("\n") + f"\n\n[Software\\\\Wine\\\\DllOverrides] {int(time.time())}\n#time=0\n{entries}"
    with open(reg, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
    missing = [n for n in ("vcruntime140_1.dll", "msvcp140_2.dll")
               if not (w.prefix / "drive_c/windows/system32" / n).is_file()]
    if missing:
        say(f"vcruntime overrides set, but {', '.join(missing)} is not in system32 yet; "
            "they only take effect once Steam has installed the redistributable")
    else:
        say("vcruntime overrides set")


# Steam's own names for its interface languages
STEAM_LANGUAGES = (
    "arabic", "brazilian", "bulgarian", "czech", "danish", "dutch", "english", "finnish", "french",
    "german", "greek", "hungarian", "indonesian", "italian", "japanese", "koreana", "latam",
    "norwegian", "polish", "portuguese", "romanian", "russian", "schinese", "spanish", "swedish",
    "tchinese", "thai", "turkish", "ukrainian", "vietnamese",
)


def set_reg_string(reg, section, name, value):
    """Set a string value in a Wine registry file. The wrapper must be stopped."""
    with open(reg, encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    line = f'"{name}"="{value}"\n'
    header = "[" + section.replace("\\", "\\\\") + "]"
    m = re.search(rf"^{re.escape(header)}[^\n]*\n(?:#[^\n]*\n)*", text, re.M | re.I)
    if m:
        nxt = text.find("\n[", m.end() - 1)
        end = len(text) if nxt == -1 else nxt + 1
        body = re.sub(rf'^"{re.escape(name)}"=[^\n]*\n', "", text[m.end():end], flags=re.M)
        text = text[:m.end()] + line + body + text[end:]
    else:
        text = text.rstrip("\n") + f"\n\n{header} {int(time.time())}\n#time=0\n{line}"
    with open(reg, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)


def set_steam_language(w, language):
    """Steam's interface language. The wrapper must be stopped.

    The client reads it from Steamsteamglobal; changing only Software\\Valve\\Steam
    leaves it in English."""
    set_reg_string(w.prefix / "user.reg", r"Software\Valve\Steam", "Language", language)
    set_reg_string(w.prefix / "user.reg", r"Software\Valve\Steamsteamglobal", "Language", language)
    say(f"Steam language set to {language}")


def screen_size():
    out = subprocess.run(["/usr/sbin/system_profiler", "SPDisplaysDataType"], capture_output=True, text=True).stdout
    m = re.search(r"Resolution:\s*(\d+)\s*x\s*(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def manifest(w, appid):
    man = w.steam / f"steamapps/appmanifest_{appid}.acf"
    return man.read_text(errors="replace") if man.is_file() else ""


def installed(w, appid):
    m = re.search(r'"StateFlags"\s+"(\d+)"', manifest(w, appid))
    return bool(m) and int(m.group(1)) == 4


def game_project(w, appid):
    """Unreal project name, from <installdir>/<Project>/Binaries/Win64/*-Shipping.exe."""
    m = re.search(r'"installdir"\s+"([^"]+)"', manifest(w, appid))
    if not m:
        return None
    for exe in (w.steam / "steamapps/common" / m.group(1)).glob("*/Binaries/Win64/*-Shipping.exe"):
        return exe.parent.parent.parent.name
    return None


def settings_ini(w, project):
    return w.user_dir() / f"AppData/Local/{project}/Saved/Config/Windows/GameUserSettings.ini"


def set_resolution(ini, width, height):
    """Windowed fullscreen at width x height. The game must be closed.

    Unreal keeps these keys in its GameUserSettings section, or in the game's
    own subclass section (e.g. [/Script/Game.MyGameUserSettings]); missing keys
    go into the section that already holds the settings."""
    keys = {
        "ResolutionSizeX": width, "ResolutionSizeY": height,
        "LastUserConfirmedResolutionSizeX": width, "LastUserConfirmedResolutionSizeY": height,
        "FullscreenMode": 1, "LastConfirmedFullscreenMode": 1, "PreferredFullscreenMode": 1,
    }
    with open(ini, encoding="utf-8", errors="surrogateescape", newline="") as f:
        text = f.read()
    nl = "\r\n" if "\r\n" in text else "\n"
    headers = list(re.finditer(r"^\[[^\]\r\n]*GameUserSettings\][^\r\n]*\r?\n", text, re.M))
    def section_with(key):
        for h in headers:
            nxt = re.search(r"^\[", text[h.end():], re.M)
            body = text[h.end():h.end() + nxt.start()] if nxt else text[h.end():]
            if re.search(rf"^{key}=", body, re.M):
                return h
        return None
    target = section_with("Version") or section_with("ResolutionSizeX") or (headers[0] if headers else None)
    for k, v in keys.items():
        if re.search(rf"^{k}=", text, re.M):
            text = re.sub(rf"^{k}=[^\r\n]*", f"{k}={v}", text, flags=re.M)
        else:
            if target is None:
                text = text.rstrip("\r\n") + f"{nl}{nl}[/Script/Engine.GameUserSettings]{nl}"
                headers = list(re.finditer(r"^\[[^\]\r\n]*GameUserSettings\][^\r\n]*\r?\n", text, re.M))
                target = headers[-1]
            text = text[:target.end()] + f"{k}={v}{nl}" + text[target.end():]
            headers = list(re.finditer(r"^\[[^\]\r\n]*GameUserSettings\][^\r\n]*\r?\n", text, re.M))
            target = section_with("Version") or section_with(k)
    with open(ini, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write(text)
    say(f"game set to {width}x{height}, windowed fullscreen")


def game_icon(w):
    games = w.steam / "steam/games"
    icos = sorted(games.glob("*.ico"), key=lambda p: p.stat().st_mtime) if games.is_dir() else []
    if not icos:
        return None
    out = CACHE / f"icon-{w.app.stem}"
    shutil.rmtree(out, ignore_errors=True)
    iconset = out / "icon.iconset"
    iconset.mkdir(parents=True)
    png = out / "icon.png"
    run(["/usr/bin/sips", "-s", "format", "png", str(icos[-1]), "--out", str(png)], capture_output=True)
    for s in (16, 32, 128, 256):
        for suffix, px in (("", s), ("@2x", s * 2)):
            if px <= 256:
                run(["/usr/bin/sips", "-z", str(px), str(px), str(png),
                     "--out", str(iconset / f"icon_{s}x{s}{suffix}.png")], capture_output=True)
    icns = out / "icon.icns"
    run(["/usr/bin/iconutil", "-c", "icns", str(iconset), "-o", str(icns)], capture_output=True)
    return icns


def make_launcher(w, name):
    folder = Path("/Applications") if os.access("/Applications", os.W_OK) else HOME / "Applications"
    app = folder / f"{name}.app"
    if app.exists():
        shutil.rmtree(app)
    script = 'do shell script "open " & quoted form of "{}"'.format(str(w.app).replace('"', '\\"'))
    run(["/usr/bin/osacompile", "-o", str(app), "-e", script], capture_output=True)
    icns = game_icon(w)
    if icns:
        shutil.copy(icns, app / "Contents/Resources/applet.icns")
        shutil.copy(icns, w.contents / "Resources/Configure.icns")
    run(["/usr/bin/codesign", "--force", "--deep", "-s", "-", str(app)], capture_output=True)
    os.utime(app)
    say(f"launcher: {app}")


def wait_for(cond, every=10, timeout=None):
    """Wait until cond() is true. Returns False when the timeout expires.

    Existing callers pass no timeout and keep waiting forever, exactly as
    before; the launcher subcommands below do pass one so a blocked start
    reports itself instead of hanging.
    """
    start = time.time()
    while not cond():
        if timeout is not None and time.time() - start > timeout:
            return False
        time.sleep(every)
    return True


def game_running():
    return pgrep(r"Win64-Shipping\.exe")


# ---------------------------------------------------------------- launcher control

STEAM_WIN = "C:\\Program Files (x86)\\Steam"


def installdir(w, appid):
    m = re.search(r'"installdir"\s+"([^"]+)"', manifest(w, appid))
    return (w.steam / "steamapps/common" / m.group(1)) if m else None


def game_stub(w, appid):
    """The game's own launcher (Unreal's BootstrapPackagedGame) inside the library."""
    d = installdir(w, appid)
    exe = d / f"{d.name}.exe" if d else None
    return exe if exe and exe.is_file() else None


def shipping_exe(w, appid):
    d = installdir(w, appid)
    if not d:
        return None
    for exe in d.glob("*/Binaries/Win64/*-Shipping.exe"):
        return exe
    return None


def run_in_prefix(w, *lines):
    """Run a short .bat inside the prefix.

    Wine's start.exe cannot pass arguments to the program it starts, so a batch
    file is the only way to call `steam.exe -applaunch <id>` on a running
    wrapper.
    """
    bat = w.prefix / "drive_c/pukey_task.bat"
    bat.write_bytes(("@echo off\r\n" + "\r\n".join(lines) + "\r\n").encode())
    try:
        subprocess.run([str(w.launcher), "WSS-installer", str(bat)], capture_output=True)
    finally:
        bat.unlink(missing_ok=True)


def stub_running(w, appid):
    exe = game_stub(w, appid)
    return bool(exe) and pgrep(re.escape(exe.name))


def wait_for_game(a, w):
    if wait_for(game_running, 2, timeout=a.timeout):
        say("game is up")
        return
    if stub_running(w, a.appid):
        die('the launcher is waiting: click No on the "Microsoft Visual C++" dialog')
    die("the game did not start; run `install.py status` to see what is running")


def cmd_run(a):
    w = Wrapper(WRAPPERS / f"{a.name}.app")
    w.check()
    if game_running():
        say("the game is already running")
        return
    if w.running():
        # `open` on an already-running app only brings it forward, so poke the
        # running Steam instead of restarting the whole wrapper.
        say("the wrapper is up, asking Steam to launch the game")
        run_in_prefix(w, f'start "" "{STEAM_WIN}\\steam.exe" -applaunch {a.appid}')
    else:
        say("starting the wrapper")
        run(["/usr/bin/open", str(w.app)])
    wait_for_game(a, w)


def cmd_open(a):
    w = Wrapper(WRAPPERS / f"{a.name}.app")
    w.check()
    if not w.running():
        die("the wrapper is not running; use `install.py run`")
    if game_running():
        say("the game is already running")
        return
    say("asking Steam to launch the game")
    run_in_prefix(w, f'start "" "{STEAM_WIN}\\steam.exe" -applaunch {a.appid}')
    wait_for_game(a, w)


def cmd_exit(a):
    w = Wrapper(WRAPPERS / f"{a.name}.app")
    w.check()
    if not w.running():
        say("the wrapper is not running")
        return
    names = [x.name for x in (shipping_exe(w, a.appid), game_stub(w, a.appid)) if x]
    if names and (game_running() or stub_running(w, a.appid)):
        say("closing the game")
        run_in_prefix(w, *[f'taskkill /IM "{n}"' for n in names])
        wait_for(lambda: not (game_running() or stub_running(w, a.appid)), 1, timeout=15)
    w.stop()
    say("wrapper shut down")


def cmd_status(a):
    w = Wrapper(WRAPPERS / f"{a.name}.app")
    if not w.app.exists():
        die(f"wrapper not found: {w.app}")
    print(f"wrapper   {'running' if w.running() else 'not running'}")
    print(f"steam     {'running' if pgrep(r'steam\.exe') else 'not running'}")
    if game_running():
        print("game      running")
    elif stub_running(w, a.appid):
        print('game      launcher waiting (click No on the "Microsoft Visual C++" dialog)')
    else:
        print("game      not running")


# ---------------------------------------------------------------- commands

def target_size(a):
    if a.width and a.height:
        return a.width, a.height
    return screen_size() or die("could not read the display resolution; pass --width and --height")


def cmd_install(a):
    check_host()
    size = target_size(a)
    version = a.template or newest_template()
    template = get_template(version)
    engine = get_engine(a.engine)
    w = build_wrapper(a.name, a.appid, template, engine)
    install_steam(w)
    set_retina(w)
    set_vcruntime_overrides(w)
    if a.language:
        set_steam_language(w, a.language)

    say("opening Steam: log in and install the game. This script continues when the download finishes.")
    run(["/usr/bin/open", str(w.app)])
    wait_for(lambda: installed(w, a.appid))
    wait_for(lambda: game_project(w, a.appid) is not None, 5)
    project = game_project(w, a.appid)
    say("game installed")

    pw.patch(w.app)  # the DLL is replaced, not rewritten, so a running Steam is fine
    say("video patch applied")
    make_launcher(w, a.name)

    ini = settings_ini(w, project)
    if not ini.is_file():
        say("starting the game once so it writes its settings file. Quit the game when you reach the main menu.")
        if not game_running():
            run(["/usr/bin/open", str(w.app)])
        wait_for(ini.is_file, 5)
        wait_for(lambda: not game_running(), 5)
    w.stop()
    set_resolution(ini, *size)
    say(f"done. Start the game with '{a.name}' in Applications.")


def cmd_fix(a):
    w = Wrapper(a.wrapper)
    w.check()
    size = target_size(a)
    w.stop()
    pw.patch(w.app)
    say("video patch applied")
    set_retina(w)
    set_vcruntime_overrides(w)
    if a.language:
        set_steam_language(w, a.language)
    project = game_project(w, a.appid)
    if project and settings_ini(w, project).is_file():
        set_resolution(settings_ini(w, project), *size)
    else:
        say("the game has no settings file yet; start and quit the game once, then run this command again")
    if not a.no_launcher:
        make_launcher(w, a.name)
    say("done")


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--appid", type=int, default=4150720, help="Steam AppID (default 4150720)")
    common.add_argument("--name", default="PUKEY GODDESS SHOT TRICK", help="name of the wrapper and the launcher")
    common.add_argument("--width", type=int, help="game resolution (default: the display's resolution)")
    common.add_argument("--height", type=int)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("install", parents=[common], help="new wrapper, Steam, the game and all fixes")
    i.add_argument("--template", help="template version (default: the newest)")
    i.add_argument("--engine", default=DEFAULT_ENGINE, help=f"Wine engine (default {DEFAULT_ENGINE})")
    f = sub.add_parser("fix", parents=[common], help="apply the fixes to an existing wrapper")
    f.add_argument("wrapper")
    f.add_argument("--no-launcher", action="store_true", help="do not add a launcher to Applications")
    for p in (i, f):
        p.add_argument("--language", choices=STEAM_LANGUAGES, metavar="LANG",
                       help="Steam interface language, e.g. schinese, japanese, french (default: leave as is)")
    for name, fn, hlp in (
        ("run", cmd_run, "launch the game, starting the wrapper if it is not running"),
        ("open", cmd_open, "wrapper is up but the game is not: launch the game"),
        ("exit", cmd_exit, "quit the game and shut the wrapper down"),
        ("status", cmd_status, "show wrapper / Steam / game state"),
    ):
        p = sub.add_parser(name, parents=[common], help=hlp)
        if name in ("run", "open"):
            p.add_argument("--timeout", type=int, default=180,
                           help="seconds to wait for the game (default 180)")
    a = ap.parse_args()
    {"install": cmd_install, "fix": cmd_fix, "run": cmd_run,
     "open": cmd_open, "exit": cmd_exit, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    main()
