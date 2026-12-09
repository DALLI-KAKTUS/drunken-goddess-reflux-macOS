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

## Kurulum

1. **Sikarugir Creator** ile yeni bir wrapper oluştur:
   - Template **1.0.29** veya daha yenisi (D3DMetal 4.0b3 içerir).
   - Motor: **WS12WineSikarugir11.0_1**.
2. Wrapper ayarlarında **D3DMetal**'i aç.
3. Wrapper'a Windows Steam'i kur, oyunu indir ve bir kere çalıştır.
4. Wrapper'ı kapat ve yamayı uygula:

   ```sh
   python3 patch_winegstreamer.py ~/Applications/Sikarugir/"Oyunun Wrapperı.app"
   ```

5. Oyunu aç.

Diğer komutlar:

```sh
python3 patch_winegstreamer.py "<wrapper>.app" --check    # sadece kontrol et
python3 patch_winegstreamer.py "<wrapper>.app" --revert   # orijinal DLL'e dön
```

## Notlar

- Yama yalnızca o wrapper'ı etkiler; diğer wrapper'larına dokunmaz.
- Sikarugir motoru güncellediğinde DLL değişir. Bu durumda yamayı tekrar uygula.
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
`winegstreamer.dll`, so frames are delivered in system memory. Tested with
Template 1.0.29, WS12WineSikarugir11.0_1, D3DMetal 4.0b3 and
PUKEY GODDESS SHOT TRICK (UE 5.8). Idea taken from the CrossOver-only
"Unreal Engine videos" plugin in MacGameFix/NotProton.
