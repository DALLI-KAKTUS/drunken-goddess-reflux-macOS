# Sikarugir Unreal Video Fix

Unreal Engine oyunlarında **Sikarugir** (Wine + D3DMetal) ile oynarken videoların
siyah ya da görünmez kalması sorunu için küçük bir yama. CrossOver veya NotProton
gerektirmez.

Test edilen oyun: **PUKEY GODDESS SHOT TRICK** (Steam 4150720, Unreal Engine 5.8).
Bu oyunda ana karakter bir video olarak çiziliyor ve yama olmadan görünmüyor.

> English summary at the bottom.

## Sorun

Oyun videolarını Media Foundation ile oynatıyor. Wine'daki video çözücü
(`winegstreamer.dll`) kendini *D3D11-aware* olarak tanıtıyor, bu yüzden oyun
video karelerini GPU dokusu (NV12) olarak istiyor. D3DMetal'de bu yol bozuk:

- **D3DMetal 3.0:** Doku oluşturulamıyor
  (`MTLTextureDescriptor has invalid pixelFormat (0)`) ve oyun ilk videoda kilitleniyor.
- **D3DMetal 4.0b3:** Oyun kilitlenmiyor ama video yüzeyleri boş kalıyor.

## Çözüm

Video çözücünün `MF_SA_D3D_AWARE` ve `MF_SA_D3D11_AWARE` özelliklerini `TRUE`
yerine `FALSE` yapmak. Böylece kareler oyuna normal bellekte gidiyor ve D3DMetal'in
NV12 doku yoluna hiç girilmiyor.

`patch_winegstreamer.py` bunu `winegstreamer.dll` içinde yapıyor. Sabit adres
kullanmıyor: bu iki GUID'i `IMFAttributes::SetUINT32(..., 1)` ile ayarlayan kodu
bulup `1`'i `0` yapıyor (Sikarugir Wine 11.0'da 4 bayt). Orijinal dosya
`winegstreamer.dll.orig` olarak saklanır.

Bu fikir, [MacGameFix](https://github.com/MathiasKowoll/MacGameFix) /
[NotProton](https://github.com/NotProtonNot/NotProton) içindeki CrossOver'a özel
"Unreal Engine videos" eklentisinden geliyor. O eklenti ayrıca CrossOver'ın
macOS'ta NV12'yi gizleyen hack'ini (CW HACK 26265) de kapatıyor; Sikarugir'in
Wine 11'inde bu hack olmadığı için burada gerekmiyor.

## Otomatik kurulum

Gerekenler: Apple silicon Mac, Rosetta 2, [Sikarugir](https://github.com/Sikarugir-App/Sikarugir)
(`brew install --cask Sikarugir-App/sikarugir/sikarugir`), Python 3 (Xcode Command Line Tools ile gelir)
ve oyunun Steam'de sahip olduğun bir kopyası.

```sh
git clone https://github.com/<kullanıcı>/sikarugir-unreal-video-fix
cd sikarugir-unreal-video-fix
python3 install.py install
```

`install.py install` şunları yapar:

1. Sikarugir'in en yeni Template'ini (en az 1.0.29, D3DMetal 4.0b3) ve
   **WS12WineSikarugir11.0_1** motorunu indirir. Sikarugir bunları zaten
   indirdiyse onları kullanır.
2. `~/Applications/Sikarugir/<oyun>.app` wrapper'ını kurar, D3DMetal'i açar
   ve Wine prefix'ini oluşturur.
3. Wrapper'a Windows Steam'i kurar.
4. Wine'da Retina modunu açar, böylece oyun ekranın gerçek çözünürlüğünde
   çizilir ve yazılar pikselli görünmez.
5. Steam'i açar. **Senin yapacağın tek şey:** giriş yapıp oyunu yüklemek.
   Betik indirmenin bitmesini bekler.
6. Video yamasını uygular ve Uygulamalar'a oyunun ikonuyla bir başlatıcı ekler.
7. Oyunu bir kez açar. Ana menüye gelince oyunu kapat; betik oyunu ekranının
   çözünürlüğünde pencereli tam ekrana alır.

Başka bir Unreal Engine oyunu için:

```sh
python3 install.py install --appid <Steam AppID> --name "Oyunun Adı"
```

### Var olan bir wrapper

Wrapper'ı zaten kurduysan düzeltmeleri (video yaması, Retina modu, çözünürlük,
başlatıcı) tek komutla uygula:

```sh
python3 install.py fix ~/Applications/Sikarugir/"Wrapper.app"
```

`--no-launcher` ile Uygulamalar'a başlatıcı eklenmez. `--width` ve `--height`
ile çözünürlüğü kendin seçebilirsin.

### Sadece video yaması

```sh
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Wrapper.app"            # uygula
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Wrapper.app" --check    # kontrol et
python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Wrapper.app" --revert   # geri al
```

## Pikselli yazılar

Wine macOS'ta varsayılan olarak Retina modunu kapalı çalıştırır: oyun ekranın
yarı çözünürlüğünde çizilir ve macOS onu büyütür, yazılar pikselli görünür.
`install.py`, wrapper'da `HKCU\Software\Wine\Mac Driver\RetinaMode = "y"`
ayarını yapar ve oyunun `GameUserSettings.ini` dosyasında çözünürlüğü ekranın
kendi çözünürlüğüne, modu pencereli tam ekrana çeker.

Oyun yavaşlarsa oyunun grafik ayarlarından 3D çözünürlüğünü (Resolution
Quality / Screen Percentage) düşür. Yazılar keskin kalır.

## Notlar

- Yama yalnızca o wrapper'ı etkiler; diğer wrapper'larına dokunmaz.
- Sikarugir motoru güncellediğinde DLL değişir. Bu durumda `install.py fix` ile yamayı tekrar uygula.
- Bazı oyunlar video karelerini GPU dokusu olarak bekleyebilir. Sorun çıkarsa
  `--revert` ile geri al.
- Oyun Wine'ın `winegstreamer.dll`'i yerine kendi video çözücüsünü
  kullanıyorsa bu yama işe yaramaz.

---

## English

Unreal Engine games that play videos through Media Foundation show black or
invisible video surfaces under Sikarugir with D3DMetal: Wine's decoder is
D3D11-aware, so frames arrive as NV12 textures, which D3DMetal 3.0 cannot create
and D3DMetal 4.0b3 leaves empty. `patch_winegstreamer.py` sets the decoders'
`MF_SA_D3D_AWARE` / `MF_SA_D3D11_AWARE` to `FALSE` in the wrapper's
`winegstreamer.dll`, so frames are delivered in system memory. `install.py install`
builds a Sikarugir wrapper (latest template, Wine 11 engine, D3DMetal), installs
Steam, turns on Wine's Retina mode (sharp text), waits for you to log in and
install the game, then applies the patch, sets windowed fullscreen at the
display's resolution and adds a launcher to /Applications. `install.py fix`
applies the same fixes to an existing wrapper. Tested with
Template 1.0.29, WS12WineSikarugir11.0_1, D3DMetal 4.0b3 and
PUKEY GODDESS SHOT TRICK (UE 5.8). Idea taken from the CrossOver-only
"Unreal Engine videos" plugin in MacGameFix/NotProton.
