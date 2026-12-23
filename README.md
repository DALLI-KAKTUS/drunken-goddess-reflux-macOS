# Drunken Goddess Reflux on macOS (Sikarugir)

Play **PUKEY GODDESS SHOT TRICK** (Steam app 4150720, also known as
*Drunken Goddess Reflux*) on an Apple silicon Mac with
[Sikarugir](https://github.com/Sikarugir-App/Sikarugir), the free Wine wrapper.
No CrossOver and no NotProton needed.

Out of the box the game has three problems under Sikarugir. This repo fixes all of them:

| Problem | Cause | Fix |
| --- | --- | --- |
| Freezes on the language screen | D3DMetal 3.0 cannot create the NV12 texture the background video needs (`MTLTextureDescriptor has invalid pixelFormat (0)`) | A wrapper with D3DMetal 4.0b3 (Sikarugir Template 1.0.29+) and the Wine 11 engine |
| The character is invisible during play | She is a video. Wine's decoder hands frames over as D3D11 textures, which come out empty on D3DMetal | Patch `winegstreamer.dll` so the decoder delivers frames in system memory |
| Pixelated text | Wine runs without Retina mode, so the game renders at half resolution and macOS scales it up | Turn on Wine's Retina mode and set the game to windowed fullscreen at the display's resolution |

## Requirements

- An Apple silicon Mac (D3DMetal does not exist on Intel Macs)
- Rosetta 2: `softwareupdate --install-rosetta --agree-to-license`
- Sikarugir: `brew install --cask Sikarugir-App/sikarugir/sikarugir`
- Python 3 (comes with the Xcode Command Line Tools: `xcode-select --install`)
- The game on your Steam account

## Install

```sh
git clone https://github.com/DALLI-KAKTUS/drunken-goddess-reflux-macOS.git
cd drunken-goddess-reflux-macOS
python3 install.py install
```

`install.py install`:

1. Downloads Sikarugir's newest template (1.0.29 or newer, with D3DMetal 4.0b3)
   and the **WS12WineSikarugir11.0_1** engine. If Sikarugir already downloaded
   them, those copies are used.
2. Builds `~/Applications/Sikarugir/PUKEY GODDESS SHOT TRICK.app`, turns on
   D3DMetal and creates the Wine prefix.
3. Installs Windows Steam in the wrapper. If Steam's setup window opens, click
   *Install* and untick *Run Steam* at the end.
4. Turns on Wine's Retina mode.
5. Opens Steam. **Log in and install the game.** The script waits for the
   download to finish.
6. Applies the video patch and adds a launcher with the game's icon to
   `/Applications`.
7. Starts the game once so it writes its settings file. **Quit the game when you
   reach the main menu.** The script then sets windowed fullscreen at your
   display's resolution.

After that, start the game from **PUKEY GODDESS SHOT TRICK** in Applications.

### Existing wrapper

If you already have a Sikarugir wrapper with Steam and the game (Template
1.0.29+ and a Wine 11 engine), apply the fixes in one go:

```sh
python3 install.py fix ~/Applications/Sikarugir/"Your Wrapper.app"
```

`--no-launcher` skips the launcher in Applications. `--width` and `--height`
choose another resolution. `--language schinese` (or `japanese`, `french`, ...)
sets the language of the Steam client; it also works with `install`. The game
has its own language menu.

### Video patch only

```sh
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Your Wrapper.app"            # apply
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Your Wrapper.app" --check    # report only
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Your Wrapper.app" --revert   # restore the original
```

### Other Unreal Engine games

The same problems hit other Unreal Engine games that play videos through Media
Foundation. Try:

```sh
python3 install.py install --appid <Steam AppID> --name "Game Name"
```

## How the video patch works

Unreal's WmfMedia player asks Wine's H.264 decoder for frames. The decoder
advertises `MF_SA_D3D_AWARE` and `MF_SA_D3D11_AWARE`, so the game hands it a
D3D11 device and gets NV12 textures back. D3DMetal 3.0 cannot create those
textures and the game freezes; D3DMetal 4.0b3 creates them, but they stay
empty, so a character drawn from a video is invisible.

`patch_winegstreamer.py` finds every

```
lea  rdx, [rip + MF_SA_D3D_AWARE or MF_SA_D3D11_AWARE]
mov  r8d, 1
call [rax + 0xa8]        ; IMFAttributes::SetUINT32
```

in the wrapper's x86_64 `winegstreamer.dll` and changes the `1` to `0`
(4 bytes in Sikarugir Wine 11.0). The decoder then delivers frames in system
memory and the D3DMetal texture path is never used. It looks for the code
pattern instead of fixed offsets, keeps the original as
`winegstreamer.dll.orig`, and replaces the file instead of rewriting it, so a
running Steam is not affected.

The idea comes from the CrossOver-only "Unreal Engine videos" plugin in
[MacGameFix](https://github.com/MathiasKowoll/MacGameFix) and
[NotProton](https://github.com/NotProtonNot/NotProton). That plugin also turns
off CrossOver's "hide NV12 on macOS" hack (CW HACK 26265); Sikarugir's Wine 11
does not have that hack, so it is not needed here.

## Notes

- Everything happens inside the one wrapper; other wrappers are not touched.
- When Sikarugir updates the wrapper's engine, the DLL is replaced. Run
  `install.py fix` again.
- If the game runs slowly at full resolution, lower the 3D resolution
  (Resolution Quality) in the game's graphics settings. Text stays sharp.
- If another game misbehaves with the patch, undo it with
  `patch_winegstreamer.py --revert`.
- Not affiliated with Sikarugir, CodeWeavers, Valve or the game's developer.

## License

[MIT](LICENSE). This repo contains only the scripts; it does not ship Wine,
D3DMetal or any game files.
