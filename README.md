# Makro Studio

Aplikasi desktop Windows untuk **Auto Clicker**, **Macro Recorder (Mouse & Keyboard)**, **Step Editor**, dan **Global Hotkey**.

## Fitur Utama
- **Auto Clicker**: Interval jam/menit/detik/ms + *Random Offset*, pilihan tombol (`Left`, `Right`, `Middle`), `Single`/`Double` click, `Repeat N` atau *Until Stopped*, serta target kursor `Current` atau `Pick Location (X, Y)`.
- **Macro Recorder (Mouse + Keyboard)**: Merekam klik mouse (`down`/`up`), **drag mouse** (otomatis terekam saat menekan & menyeret mouse meskipun opsi gerakan bebas dimatikan), scroll wheel, opsi `Rekam gerakan kursor bebas`, serta input keyboard (`key down`/`key up`, tombol ditahan, dan kombinasi seperti `Ctrl+C`, `Alt+Tab`).
- **Saved Records Library (`macros/`) & Step Editor**: Quick save 1-klik (`Simpan / Ctrl+S`), opsi **Auto-save hasil rekam**, dropdown **Rekaman Tersimpan** dengan **Live Auto-Refresh** (`QFileSystemWatcher` otomatis menyegarkan daftar saat ada file baru), tombol **Refresh (F5)** untuk memuat ulang file aktif dari disk tanpa perlu restart aplikasi, tombol **Buka Folder** (`macros/`), `Save As...` / `Import File...` `.json`, auto-restore rekaman terakhir saat aplikasi dibuka, serta edit/duplikat/urutkan step.
- **Global Hotkey & Failsafe**: Default `F6` (Auto Clicker), `F7` (Record/Stop), `F8` (Play/Stop), `F9` (Emergency Stop), dapat dikustomisasi dan tetap aktif saat window di-minimize atau di system tray.

## Cara Menjalankan
Bisa langsung klik shortcut **Makro Studio** di Desktop, atau masuk ke folder `MakroStudio` lalu klik dua kali [`launch.bat`](launch.bat).

Jika ingin membuat ulang shortcut di Desktop:
Jalankan file [`create_desktop_shortcut.bat`](create_desktop_shortcut.bat).

Atau jalankan lewat terminal:

```powershell
cd D:\Application\Makro\MakroStudio
.\.venv\Scripts\python.exe -m makro_studio.main
```

## Menjalankan Unit Tests
```powershell
.\.venv\Scripts\pytest.exe -v
```
