<div align="center">

# Makro Studio

### Native Windows auto clicker, global mouse and keyboard macro recorder, and visual step editor written in Rust.

**Single `3.28 MB` standalone executable · zero-lag dynamic mouse hook · 1 ms WinMM timer precision · zero runtime dependencies.**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D6?style=flat-square)](Cargo.toml)
[![Rust](https://img.shields.io/badge/Rust-2024%20Edition-DEA584?style=flat-square)](Cargo.toml)
[![UI](https://img.shields.io/badge/UI-egui%20%2F%20eframe%200.31-2563EB?style=flat-square)](Cargo.toml)
[![Binary](https://img.shields.io/badge/Binary-3.28%20MB%20Standalone-0EA5E9?style=flat-square)](Cargo.toml)
[![Tests](https://img.shields.io/badge/Tests-9%20Passed-22C55E?style=flat-square)](tests/core_tests.rs)
[![License](https://img.shields.io/badge/License-MIT-64748B?style=flat-square)](LICENSE)

**[English](#english) · [Bahasa Indonesia](#bahasa-indonesia)**

<code>.\MakroStudio.exe</code>

</div>

---

<a id="english"></a>
## English

**[Features](#en-features) · [Tutorial](#en-tutorial) · [Shortcuts](#en-shortcuts) · [Architecture](#en-architecture) · [FAQ](#en-faq)**

<a id="en-features"></a>
### Features

| Category | Technical Details |
| :--- | :--- |
| **Flexible Auto Clicker** | Configurable hours/minutes/seconds/milliseconds interval (minimum `1 ms`), optional **Random Offset (±ms)** jitter, `Left` / `Right` / `Middle` mouse button, `Single` or `Double` click, repeat count or until-stopped, and target cursor mode (`Current Position` or `Pick Fixed X, Y`). |
| **Global Macro Recorder** | Captures mouse clicks (`Down` / `Up`), cursor drags automatically while a mouse button is held (filtered by configurable movement interval and pixel distance thresholds), mouse scroll wheel, single keys, and modifier combinations (`Ctrl`, `Shift`, `Alt`, `Win`). |
| **Visual Step Editor** | Interactive step table supporting multi-selection (`Ctrl` / `Shift`), instant duplication (`Ctrl+D`), row reordering (`Up` / `Down`), manual step insertion and parameter editing (button, coordinates, key, delay ms), and batch deletion (`Delete`). |
| **Game Mode (Hardware Scan-Code)** | Sends keyboard inputs with `KEYEVENTF_SCANCODE` via Win32 `SendInput` for PC games and DirectInput engines that ignore synthetic virtual-key events. |
| **Zero-Lag Dynamic Mouse Hook** | Installs `WH_MOUSE_LL` strictly while recording or picking screen coordinates. During idle and playback, the mouse hook is completely unhooked (`UnhookWindowsHookEx`) so high-polling gaming mice (`1000 Hz`) move with zero added latency. |
| **Modular JSON Storage** | Saves each macro as human-readable JSON under [macros/](macros/) and persists app settings in `makro_config.json`, with on-demand disk refresh (`F5`), optional auto-save after recording, and automatic reload of the last opened macro. |
| **Anti-Stuck-Key Failsafe (`F9`)** | Pressing the global **Emergency Stop** hotkey (`F9`) terminates playback and auto-clicking immediately and automatically releases any held keyboard keys or mouse buttons. |

<a id="en-tutorial"></a>
### Tutorial & Usage

#### 1. Installation

**Option A — Prebuilt Binary (Recommended)**
1. Download `MakroStudio.exe` (and `SHA256SUMS.txt` to verify checksums) from [Releases](../../releases).
2. Double-click `MakroStudio.exe` directly — no Python or external runtime required.
   - Optional local helper scripts in the repository: [launch.bat](launch.bat) starts the binary, and [create_desktop_shortcut.bat](create_desktop_shortcut.bat) creates a Desktop `.lnk` shortcut with [assets/app.ico](assets/app.ico).

**Option B — Build from Source**
Requires a Rust toolchain (`cargo`) on Windows:

```powershell
git clone https://github.com/Asharuu/Makro-Studio.git
cd Makro-Studio
cargo test
cargo build --release
```

The release binary is compiled to `target\release\makro-studio.exe` (configured with `opt-level = "z"`, `lto = "fat"`, `codegen-units = 1`, `panic = "abort"`, and `strip = true`).

#### 2. Basic Scenario: Auto Clicker

1. Open the **Auto Clicker** tab.
2. Set the click interval using Hours, Minutes, Seconds, or Milliseconds (for example `100 ms` = 10 clicks/second).
3. *(Optional)* Enter a **Random Offset** (e.g. `15 ms`) to randomize intervals within `100 ± 15 ms`.
4. Select the mouse button (`Left`, `Right`, `Middle`), click type (`Single`, `Double`), and repeat mode (`Until Stopped` or exact count).
5. Choose cursor targeting:
   - **Current Position**: clicks wherever your pointer is located.
   - **Fixed Location**: click **Pick Location**, then click the target screen point to fill `X, Y`.
6. Press **`F6`** (or click **Start**) to start clicking, and press **`F6`** again to stop.

#### 3. Advanced Scenario: Record, Edit & Play Macros in Game Mode

1. Open the **Macro Recorder & Editor** tab.
2. *(Optional)* Toggle **Record free cursor movement** (mouse drags while holding a button are recorded automatically even when unchecked) and **Auto-save after recording**.
3. Press **`F7`** (or click **Record**). The top-right badge turns red (**RECORDING**). Perform your mouse and keyboard actions, then press **`F7`** again to stop.
4. Refine the recorded timeline in the Step Editor:
   - Select multiple steps with `Shift` (range) or `Ctrl` (individual rows).
   - Press **`Ctrl+D`** to duplicate selected steps, move rows up/down, double-click a step to edit its delay/button/key, or press **`Delete`** to remove steps.
   - Use **`Ctrl+N`** to create a new macro file (optionally copying current steps into the new file), **`Ctrl+S`** to save to `macros/`, and **`F5`** to reload changes edited externally on disk.
5. Configure playback options:
   - **Speed** (`0.1x`–`10.0x`), **Loop count** or **Loop continuously**, and **Loop delay (ms)**.
   - Enable **Scan-code mode (Game)** when targeting PC games that read hardware scan codes.
6. Press **`F8`** to start playback (**PLAYING**) and press **`F8`** again to stop normally.

#### 4. Failsafe & Error Handling

- **Emergency Stop (`F9`):** Press **`F9`** at any time to immediately halt both the Auto Clicker and Macro Player and release all held mouse buttons and keyboard keys (`release_all_held` in [src/core/player.rs](src/core/player.rs)).
- **Dangling Inputs on Recording Stop:** If you stop recording while a key or mouse button is still physically pressed, [src/core/recorder.rs](src/core/recorder.rs) automatically appends the balancing `KeyUp` / `MouseUp` step so playback never gets stuck.

<a id="en-shortcuts"></a>
### Shortcuts & Configuration

#### Global Hotkeys (Work System-Wide / In-Game)

| Hotkey | Configurable? | Action |
| :--- | :---: | :--- |
| `F6` | Yes | Toggle Auto Clicker start / stop |
| `F7` | Yes | Toggle Macro Recorder start / stop |
| `F8` | Yes | Toggle Macro Playback start / stop |
| `F9` | Yes | **Emergency Stop** — halts all automation and releases held keys/buttons |

*(Customize all global hotkeys in the **Hotkeys & Settings** tab; saved in `makro_config.json`.)*

#### Step Editor Shortcuts (In-App)

| Shortcut | Scope | Action |
| :--- | :--- | :--- |
| `Ctrl+N` | In-App | Create a new macro configuration (with optional copy of active steps) |
| `Ctrl+S` | In-App | Save the active macro document to `.json` |
| `Ctrl+D` | In-App | Duplicate the currently selected step(s) directly below |
| `Delete` | In-App | Delete all selected steps |
| `F5` | In-App | Refresh saved macro list and reload files from `macros/` |

<a id="en-architecture"></a>
### Architecture & Performance

```text
MakroStudio/
├── assets/app.ico                # Application icon used by shortcut helper
├── macros/                       # Saved JSON macro documents
├── src/
│   ├── main.rs                   # eframe entry point & window setup
│   ├── lib.rs                    # Library export for integration testing
│   ├── core/
│   │   ├── models.rs             # MacroStep, MacroDocument, AutoClickConfig, AppConfig
│   │   ├── win32_hooks.rs        # On-demand WH_MOUSE_LL + WH_KEYBOARD_LL hooks & HotkeyMatcher
│   │   ├── win32_input.rs        # Win32 SendInput + multi-monitor virtual screen normalization
│   │   ├── keys.rs               # VK code, scan code, extended key, & display formatting
│   │   ├── recorder.rs           # Event capture, drag filtering, & dangling input balancing
│   │   ├── player.rs             # WinMM 1 ms timer, hybrid sleep, speed scaling, & safe release
│   │   ├── autoclicker.rs        # Dedicated auto-click thread with jitter & repeat limits
│   │   └── storage.rs            # JSON persistence & Windows filename sanitization
│   └── ui/
│       ├── app.rs                # Main egui interface, step table, & keyboard shortcuts
│       ├── dialogs.rs            # Step editor, hotkey picker, & new-config modals
│       └── theme.rs              # Color palette and visual tokens
└── tests/core_tests.rs           # 9 unit & integration tests (FakeSender, hooks, storage, coords)
```

1. **On-Demand Low-Level Hooking ([src/core/win32_hooks.rs](src/core/win32_hooks.rs)):** Permanent `WH_MOUSE_LL` hooks intercept every pointer packet on `1000 Hz` mice and cause visible stutter. Makro Studio attaches `WH_MOUSE_LL` exclusively while recording or picking coordinates and unhooks it immediately afterward.
2. **1 ms Multimedia Timer + Hybrid Interruptible Sleep ([src/core/player.rs](src/core/player.rs)):** Standard Windows thread sleeps have ~15.6 ms granularity. `HighResolutionTimer` wraps `timeBeginPeriod(1)` / `timeEndPeriod(1)` via RAII and pairs chunked sleeping with a short spin tail (`<= 2 ms`) for sub-millisecond timing while keeping `stop_flag` checks responsive.
3. **Multi-Monitor Coordinate Normalization ([src/core/win32_input.rs](src/core/win32_input.rs)):** Maps raw virtual-screen `(x, y)` coordinates (including negative secondary monitor offsets) into Win32 `0..=65535` absolute space.

<a id="en-faq"></a>
### FAQ

**Does Makro Studio work in PC games that ignore standard macros?**
Yes. Enable **Scan-code mode (Game)** in playback settings so keyboard events are dispatched with hardware scan codes (`KEYEVENTF_SCANCODE`) instead of virtual keys alone.

**Where are my macro files stored?**
Inside the [macros/](macros/) folder as plain `.json` files, alongside `makro_config.json` in the app directory. You can back them up, share them, or edit them directly and press `F5` to reload.

**Why doesn't my gaming mouse lag while Makro Studio is open in the background?**
Because `WH_MOUSE_LL` is not installed during idle or playback states — Windows processes your cursor movements natively until you actively press `F7` to record or pick a fixed coordinate.

---

<a id="bahasa-indonesia"></a>
## Bahasa Indonesia

**[Fitur Utama](#id-fitur) · [Tutorial](#id-tutorial) · [Shortcut](#id-shortcut) · [Arsitektur](#id-arsitektur) · [FAQ](#id-faq)**

<a id="id-fitur"></a>
### Fitur Utama

| Kategori | Detail Teknis |
| :--- | :--- |
| **Auto Clicker Fleksibel** | Interval jam/menit/detik/milidetik (minimal `1 ms`), opsi **Random Offset (±ms)** untuk variasi jeda klik, pilihan tombol (`Left`, `Right`, `Middle`), tipe klik (`Single` / `Double`), mode jumlah ulang atau tanpa batas, serta target kursor (`Kursor Saat Ini` atau `Pilih Lokasi X, Y`). |
| **Global Macro Recorder** | Merekam klik mouse (`Down` / `Up`), gerakan *mouse drag* otomatis saat tombol ditahan (dengan filter interval & jarak piksel), scroll wheel, tombol keyboard tunggal, dan kombinasi modifier (`Ctrl`, `Shift`, `Alt`, `Win`). |
| **Step Editor Visual** | Tabel step interaktif dengan **multi-selection** (`Ctrl` / `Shift`), duplikasi cepat (`Ctrl+D`), ubah urutan baris (`Naik ↑` / `Turun ↓`), tambah & edit step manual (tombol, koordinat, tombol keyboard, delay ms), dan hapus massal (`Delete`). |
| **Game Mode (Hardware Scan-Code)** | Mengirim input keyboard memakai `KEYEVENTF_SCANCODE` lewat Win32 `SendInput` agar terdeteksi oleh game PC dan engine DirectInput yang mengabaikan virtual key sintetis. |
| **Zero-Lag Dynamic Mouse Hook** | Hook `WH_MOUSE_LL` hanya dipasang saat sedang merekam atau memilih koordinat. Saat idle maupun playback, hook mouse dilepas sepenuhnya (`UnhookWindowsHookEx`) sehingga mouse gaming `1000 Hz` tetap mulus tanpa lag. |
| **Penyimpanan JSON Modular** | Menyimpan setiap makro sebagai file JSON yang mudah dibaca di folder [macros/](macros/) dan pengaturan aplikasi di `makro_config.json`, dilengkapi **Refresh (`F5`)**, opsi auto-save setelah rekam, serta muat ulang otomatis makro terakhir. |
| **Failsafe Anti-Stuck Keys (`F9`)** | Menekan hotkey global **Emergency Stop (`F9`)** menghentikan playback dan auto clicker seketika sekaligus melepas semua tombol keyboard dan mouse yang masih tertahan. |

<a id="id-tutorial"></a>
### Tutorial & Penggunaan

#### 1. Instalasi

**Opsi A — Unduh Binary Siap Pakai (Disarankan)**
1. Unduh `MakroStudio.exe` (dan `SHA256SUMS.txt` untuk verifikasi checksum) dari halaman [Releases](../../releases).
2. Klik dua kali `MakroStudio.exe` langsung — tanpa instalasi Python atau runtime tambahan.
   - Skrip bantu opsional di repositori: [launch.bat](launch.bat) untuk menjalankan binary, dan [create_desktop_shortcut.bat](create_desktop_shortcut.bat) untuk membuat shortcut Desktop lengkap dengan [assets/app.ico](assets/app.ico).

**Opsi B — Build dari Source**
Pastikan toolchain Rust (`cargo`) sudah terpasang di Windows:

```powershell
git clone https://github.com/Asharuu/Makro-Studio.git
cd Makro-Studio
cargo test
cargo build --release
```

Binary rilis dikompilasi ke `target\release\makro-studio.exe` (dengan profil `opt-level = "z"`, `lto = "fat"`, `codegen-units = 1`, `panic = "abort"`, dan `strip = true`).

#### 2. Skenario Dasar: Auto Clicker

1. Buka tab **Auto Clicker**.
2. Atur jeda klik pada kolom Jam, Menit, Detik, atau Millisecond (contoh: `100 ms` untuk 10 klik/detik).
3. *(Opsional)* Isi **Random Offset** (misal `15 ms`) agar jeda klik bervariasi di rentang `100 ± 15 ms`.
4. Pilih tombol mouse (`Left`, `Right`, `Middle`), tipe klik (`Single` atau `Double`), serta mode pengulangan (`Sampai berhenti` atau jumlah tertentu).
5. Tentukan target lokasi kursor:
   - **Kursor Saat Ini**: klik berjalan di posisi kursor mouse aktif.
   - **Lokasi Tetap**: klik **Pilih Lokasi**, lalu klik titik layar tujuan untuk mengisi koordinat `X, Y`.
6. Tekan **`F6`** (atau klik **Mulai**) untuk mulai, dan tekan **`F6`** kembali untuk berhenti.

#### 3. Skenario Lanjutan: Rekam, Edit & Putar Makro di Game Mode

1. Buka tab **Macro Recorder & Editor**.
2. *(Opsional)* Centang **Rekam gerakan kursor bebas** (gerakan *drag* saat tombol ditahan tetap terekam otomatis meski opsi ini mati) dan **Auto-save hasil rekam**.
3. Tekan **`F7`** (atau klik **Record**). Badge status kanan atas berubah merah (**RECORDING**). Lakukan aksi mouse/keyboard, lalu tekan **`F7`** lagi untuk selesai.
4. Rapikan langkah di Step Editor:
   - Pilih beberapa baris sekaligus dengan `Shift` (rentang) atau `Ctrl` (baris terpisah).
   - Tekan **`Ctrl+D`** untuk menduplikasi step terpilih, geser urutan baris naik/turun, klik dua kali baris untuk mengedit delay/tombol/koordinat, atau tekan **`Delete`** untuk menghapus.
   - Gunakan **`Ctrl+N`** untuk membuat konfigurasi makro baru (dengan opsi menyalin step aktif), **`Ctrl+S`** untuk menyimpan ke `macros/`, dan **`F5`** untuk memuat ulang file yang diedit manual di disk.
5. Atur opsi pemutaran:
   - **Speed** (`0.1x`–`10.0x`), **Loop** (jumlah atau terus-menerus), dan **Jeda Loop (ms)**.
   - Aktifkan **Scan-code mode (Game)** saat menjalankan makro di dalam game PC yang membaca hardware scan-code.
6. Tekan **`F8`** untuk mulai memutar (**PLAYING**) dan tekan **`F8`** lagi untuk berhenti normal.

#### 4. Failsafe & Penanganan Masalah

- **Emergency Stop (`F9`):** Tekan **`F9`** kapan saja untuk menghentikan Auto Clicker maupun Macro Player seketika serta melepas semua tombol keyboard/mouse yang masih tertahan (`release_all_held` di [src/core/player.rs](src/core/player.rs)).
- **Penyeimbangan Tombol Saat Stop Rekam:** Jika perekaman dihentikan ketika tombol keyboard/mouse masih ditekan, [src/core/recorder.rs](src/core/recorder.rs) otomatis menambahkan step `KeyUp` / `MouseUp` penutup agar playback tidak pernah nyangkut.

<a id="id-shortcut"></a>
### Shortcut & Konfigurasi

#### Global Hotkeys (Aktif di Seluruh Windows / Game)

| Hotkey | Bisa Diubah? | Aksi |
| :--- | :---: | :--- |
| `F6` | Ya | Toggle Auto Clicker mulai / berhenti |
| `F7` | Ya | Toggle Macro Recorder mulai / berhenti |
| `F8` | Ya | Toggle Macro Playback mulai / berhenti |
| `F9` | Ya | **Emergency Stop** — hentikan semua otomasi & lepas tombol tertahan |

*(Semua global hotkey bisa diubah di tab **Hotkey & Pengaturan** dan disimpan ke `makro_config.json`.)*

#### Shortcut Step Editor (Di Dalam Aplikasi)

| Shortcut | Cakupan | Aksi |
| :--- | :--- | :--- |
| `Ctrl+N` | In-App | Buat konfigurasi makro baru (opsi salin step aktif) |
| `Ctrl+S` | In-App | Simpan dokumen makro aktif ke `.json` |
| `Ctrl+D` | In-App | Duplikasi baris step terpilih tepat di bawahnya |
| `Delete` | In-App | Hapus seluruh baris step yang dipilih |
| `F5` | In-App | Segarkan daftar rekaman dan muat ulang file dari `macros/` |

<a id="id-arsitektur"></a>
### Arsitektur & Performa

```text
MakroStudio/
├── assets/app.ico                # Ikon aplikasi untuk pembuat shortcut Desktop
├── macros/                       # Dokumen makro tersimpan dalam format JSON
├── src/
│   ├── main.rs                   # Entry point eframe & konfigurasi jendela
│   ├── lib.rs                    # Ekspor modul library untuk integration test
│   ├── core/
│   │   ├── models.rs             # MacroStep, MacroDocument, AutoClickConfig, AppConfig
│   │   ├── win32_hooks.rs        # Hook WH_MOUSE_LL on-demand + WH_KEYBOARD_LL & HotkeyMatcher
│   │   ├── win32_input.rs        # Win32 SendInput + normalisasi koordinat multi-monitor
│   │   ├── keys.rs               # Pemetaan VK, scan code, extended key, & format nama tombol
│   │   ├── recorder.rs           # Perekaman event, filter drag, & penyeimbang input menggantung
│   │   ├── player.rs             # Timer WinMM 1 ms, hybrid sleep, skala speed, & safe release
│   │   ├── autoclicker.rs        # Thread auto-click dengan jitter & batas pengulangan
│   │   └── storage.rs            # Persistensi JSON & sanitasi nama file Windows
│   └── ui/
│       ├── app.rs                # Antarmuka egui utama, tabel step, & shortcut editor
│       ├── dialogs.rs            # Dialog edit step, perekam hotkey, & konfigurasi baru
│       └── theme.rs              # Palet warna & token tampilan
└── tests/core_tests.rs           # 9 unit & integration test (FakeSender, hook, storage, koordinat)
```

1. **Hook Dinamis On-Demand ([src/core/win32_hooks.rs](src/core/win32_hooks.rs)):** Memasang hook `WH_MOUSE_LL` secara permanen mencegat setiap paket mouse `1000 Hz` dan membuat kursor tersendat. Makro Studio hanya mengaktifkan `WH_MOUSE_LL` saat merekam atau memilih koordinat lalu langsung melepasnya.
2. **Timer Multimedia 1 ms + Hybrid Interruptible Sleep ([src/core/player.rs](src/core/player.rs)):** Resolusi sleep standar Windows berada di ~15,6 ms. `HighResolutionTimer` memanggil `timeBeginPeriod(1)` / `timeEndPeriod(1)` lewat RAII dan menggabungkan chunked sleep dengan spin tail singkat (`<= 2 ms`) untuk presisi sub-milidetik sambil tetap responsif terhadap `stop_flag`.
3. **Normalisasi Koordinat Multi-Monitor ([src/core/win32_input.rs](src/core/win32_input.rs)):** Memetakan koordinat virtual-screen `(x, y)` (termasuk offset negatif pada monitor sekunder) ke ruang absolut Win32 `0..=65535`.

<a id="id-faq"></a>
### FAQ

**Apakah Makro Studio bisa berjalan di game PC yang mengabaikan macro biasa?**
Bisa. Aktifkan opsi **Scan-code mode (Game)** pada pengaturan playback agar event keyboard dikirim dengan hardware scan code (`KEYEVENTF_SCANCODE`), bukan sekadar virtual key standar.

**Di mana file makro saya disimpan?**
Di dalam folder [macros/](macros/) sebagai file `.json` biasa, berdampingan dengan `makro_config.json` di folder aplikasi. File bisa dicadangkan, dibagikan, atau diedit manual lalu dimuat ulang dengan `F5`.

**Mengapa kursor mouse gaming tidak lag saat Makro Studio terbuka di latar belakang?**
Karena hook `WH_MOUSE_LL` tidak dipasang saat status idle maupun playback — sistem operasi memproses pergerakan mouse secara native sampai kamu menekan `F7` untuk merekam atau memilih titik koordinat.

---

<p align="center"><em>“Built for precise, readable, zero-lag Windows desktop automation.”</em></p>

## License

MIT — see [LICENSE](LICENSE).
