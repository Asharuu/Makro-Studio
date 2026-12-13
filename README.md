<div align="center">

# Makro Studio

### High-Precision Windows Auto Clicker & Global Mouse + Keyboard Macro Recorder

**Otomasi desktop tanpa bloatware, tanpa lag mouse, dan presisi waktu sub-milidetik.**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6?style=flat-square&logo=windows&logoColor=white)](https://github.com/Asharuu/Makro-Studio)
[![Rust](https://img.shields.io/badge/Rust-2024%20Edition-DEA584?style=flat-square&logo=rust&logoColor=black)](Cargo.toml)
[![UI Framework](https://img.shields.io/badge/UI-egui%20%2F%20eframe-2563EB?style=flat-square)](Cargo.toml)
[![Tests](https://img.shields.io/badge/Tests-9%20Passed-brightgreen?style=flat-square)](tests/core_tests.rs)
[![License](https://img.shields.io/badge/License-MIT-f4c430?style=flat-square)](LICENSE)

**[Fitur Utama](#fitur-utama) · [Tutorial & Cara Penggunaan](#tutorial--cara-penggunaan) · [Shortcut & Kontrol](#shortcut--tabel-kontrol) · [Arsitektur & Performa](#arsitektur--performa) · [FAQ](#faq)**

<code>MakroStudio.exe</code> · <code>cargo build --release</code>

</div>

---

## Fitur Utama

| Fitur | Deskripsi Teknis |
|:---|:---|
| **Auto Clicker Fleksibel** | Interval jam/menit/detik/ms dengan opsi *Random Jitter* (±ms) untuk pola klik manusiawi, pilihan tombol (*Left, Right, Middle*), *Single/Double click*, dan target kursor (*Current Position* atau *Pick Location X, Y*). |
| **Global Macro Recorder** | Merekam klik mouse (*Down / Up*), **mouse drag** presisi (otomatis mendeteksi drag saat tombol ditahan & digeser), scroll wheel, tombol keyboard tunggal maupun kombinasi (*Shift, Ctrl, Alt, Win*). |
| **Step Editor Visual** | Tabel step interaktif dengan **multi-selection** (Ctrl/Shift/Drag), duplikasi aksi instan (**Ctrl+D**), pemindahan urutan baris (**Naik ↑ / Turun ↓**), dan penyisipan step baru manual. |
| **Game Mode (Scan-Code)** | Simulasi input tingkat perangkat keras (*hardware scan-code / DirectInput*) untuk kompatibilitas penuh dengan game PC yang mengabaikan virtual key standar. |
| **Zero-Lag Dynamic Hook** | Hook mouse tingkat rendah (*WH_MOUSE_LL*) hanya dipasang saat merekam atau memilih koordinat. Saat idle atau playback, hook 100% dilepas dari Windows sehingga mouse bergerak native 1000Hz tanpa tersendat. |
| **Modular JSON Storage** | Setiap konfigurasi makro tersimpan rapi dalam format JSON transparan di folder [`macros/`](macros/), dilengkapi fitur **Auto-Refresh (F5)** dan auto-restore makro terakhir saat aplikasi dibuka. |
| **Failsafe Anti-Stuck Keys** | Tombol *Emergency Stop* (**F9**) menghentikan seluruh aktivitas seketika dan otomatis melepas semua tombol keyboard/mouse yang sedang tertahan. |

---

## Tutorial & Cara Penggunaan

Panduan langkah demi langkah menggunakan seluruh fitur Makro Studio.

### 1. Menjalankan & Build Aplikasi
Pilih salah satu cara berikut untuk membuka aplikasi:
- **Standalone Executable**: Klik dua kali `MakroStudio.exe` (atau ikon **Makro Studio** di Desktop) — tanpa perlu instal Python atau runtime tambahan.
- **Batch Launcher**: Masuk ke folder proyek lalu klik dua kali [`launch.bat`](launch.bat).
- **Build dari Source (Rust 2024)**:
  ```powershell
  cargo test
  cargo build --release
  ```
  Binary hasil build berada di `target/release/makro-studio.exe` (dioptimasi dengan `opt-level = "z"`, `lto = "fat"`, `panic = "abort"`, dan `strip = true` agar ukuran file sangat ringkas).
*(Tips: Jika shortcut desktop terhapus, klik dua kali [`create_desktop_shortcut.bat`](create_desktop_shortcut.bat) untuk membuatnya kembali secara otomatis).*

---

### 2. Tutorial Auto Clicker
1. Buka tab **Auto Clicker**.
2. **Atur Interval**: Tentukan jeda waktu antar-klik pada input Jam, Menit, Detik, atau Millisecond (contoh: `100 ms` untuk 10 klik per detik).
3. **Random Offset (Opsional)**: Masukkan nilai jitter acak (contoh: `15 ms`). Aplikasi akan mengklik dengan interval dinamis `100 ± 15 ms` agar tidak terdeteksi sebagai pola klik robotik yang kaku.
4. **Pilih Tombol & Mode**: Pilih tombol mouse (*Kiri, Kanan, Tengah*) dan tipe klik (*Single* atau *Double*).
5. **Target Lokasi Kursor**:
   - **Kursor Saat Ini**: Klik akan terjadi di mana pun posisi kursor mouse kamu berada.
   - **Pilih Lokasi (Koordinat Tetap)**: Klik tombol **Pilih Lokasi**, lalu klik titik di layar yang ingin kamu klik secara otomatis. Koordinat X dan Y akan terisi otomatis.
6. **Mulai & Berhenti**: Tekan hotkey **`F6`** (atau tombol *Mulai*). Tekan **`F6`** kembali untuk menghentikan klik.

---

### 3. Tutorial Merekam Makro (Mouse & Keyboard)
1. Buka tab **Macro Recorder & Editor**.
2. **Pilihan Opsi Rekaman**:
   - **Rekam gerakan kursor bebas**: Centang jika kamu ingin merekam setiap pergeseran kursor mouse saat tombol tidak ditekan. *(Jika tidak dicentang, gerakan drag mouse tetap otomatis terekam saat tombol mouse ditekan dan diseret)*.
   - **Auto-save hasil rekam**: Centang jika kamu ingin hasil rekaman langsung tersimpan otomatis ke folder `macros/` begitu selesai merekam.
3. **Mulai Merekam**: Tekan hotkey **`F7`** (atau klik tombol *Record*). Status badge di pojok kanan atas akan berubah menjadi merah (**RECORDING**).
4. **Lakukan Aksi**: Lakukan aktivitas mouse (klik, tahan drag, scroll) dan keyboard (mengetik, menahan tombol `W`/`A`/`Shift`, atau kombinasi tombol).
5. **Selesai Merekam**: Tekan kembali hotkey **`F7`**. Seluruh rekaman aksi langsung tersusun rapi di tabel editor step beserta delay presisi milidetiknya.

---

### 4. Tutorial Step Editor (Multi-Select & Duplikasi Cepat)
Jika kamu ingin menyempurnakan rekaman atau merangkai gerakan makro secara manual:
- **Memilih Baris (Multi-Selection)**:
  - Klik baris untuk memilih 1 step.
  - Tahan tombol **`Shift`** lalu klik baris lain untuk memilih seluruh rentang baris sekaligus.
  - Tahan tombol **`Ctrl`** lalu klik beberapa baris untuk memilih baris-baris tertentu secara terpisah.
- **Duplikasi Instan (`Ctrl+D`)**:
  Pilih satu atau beberapa baris aksi (misal 5 step kombo serangan), lalu tekan tombol **Duplikat** atau shortcut **`Ctrl+D`**. Kumpulan aksi yang dipilih akan langsung digandakan tepat di bawahnya.
- **Ubah Urutan Aksi**:
  Pilih baris yang ingin digeser, lalu klik **Naik ↑** atau **Turun ↓**.
- **Edit Delay atau Tombol**:
  Klik dua kali pada baris yang ingin diubah (atau klik tombol **Edit**). Kamu bisa mengubah jenis tombol, koordinat target, maupun durasi delay (ms).
- **Hapus Step**:
  Pilih baris-baris yang ingin dibuang, lalu tekan tombol keyboard **`Delete`** atau klik tombol **Hapus**.

---

### 5. Tutorial Mengelola & Membuat Konfigurasi Baru
Aplikasi mendukung penyimpanan banyak konfigurasi makro dalam format `.json`:
- **Membuat Konfigurasi Baru (`Ctrl+N`)**:
  Klik tombol **`+ Konfigurasi Baru`** (atau tekan **`Ctrl+N`**).
  - Masukkan nama konfigurasi baru (contoh: *Farming Kanan 3 Hit*).
  - **Opsi Salin Aksi**: Jika kamu ingin membuat variasi dari makro yang sedang terbuka (misal mengubah gerakan dari Kiri ke Kanan tanpa merusak file asli), centang opsi *"Salin aksi ke konfigurasi baru"*. Step akan diduplikasi ke dokumen baru yang bersih dari file lama.
- **Menyimpan Makro (`Ctrl+S`)**:
  Klik tombol **Simpan (Ctrl+S)** untuk menyimpan ke file aktif, atau gunakan **Save As...** untuk menentukan lokasi file lain.
- **Memuat Rekaman Tersimpan**:
  Pilih nama makro dari dropdown **Rekaman Tersimpan**, lalu klik **Muat Rekaman**.
- **Refresh File dari Disk (`F5`)**:
  Jika kamu mengedit file JSON makro secara manual di text editor eksternal, cukup tekan **`F5`** di Makro Studio untuk langsung memperbarui isinya tanpa perlu menutup aplikasi.

---

### 6. Tutorial Memutar Makro (Playback) & Game Mode
1. Pastikan makro yang ingin diputar sudah termuat di tabel.
2. **Pengaturan Playback**:
   - **Speed**: Ubah pengganda kecepatan (misal `1.50x` untuk 50% lebih cepat, atau `0.75x` untuk lebih lambat).
   - **Loop**: Tentukan berapa kali makro harus diulang, atau centang opsi **Loop terus** untuk memutar tanpa batas.
   - **Jeda Loop**: Tentukan durasi istirahat (ms) di antara setiap siklus loop.
   - **Scan-code mode (Game)**: Wajib dicentang jika makro digunakan di dalam game PC (misal Roblox, Minecraft, game FPS/RPG) yang membaca hardware scan-code (`KEYEVENTF_SCANCODE`) agar tombol tidak terabaikan oleh engine game.
3. **Mulai Memutar**: Tekan hotkey **`F8`** (atau klik tombol *Play*). Indikator status akan berubah hijau (**PLAYING**).
4. **Berhenti**: Tekan kembali **`F8`** untuk menghentikan pemutaran secara normal.

---

### 7. Failsafe Emergency Stop
Jika terjadi kesalahan konfigurasi, makro mengklik di luar kendali, atau perulangan tanpa henti yang menghalangi kontrol mouse:
> **Tekan tombol `F9` kapan saja.**
>
> Emergency Stop akan langsung mematikan thread pemutar, menghentikan auto clicker, dan **otomatis melepas seluruh tombol keyboard dan mouse yang sedang tertahan**, mengembalikan kontrol penuh komputermu seketika.

---

## Shortcut & Tabel Kontrol

### Global Hotkeys (Bekerja di Seluruh Windows / Game)
| Hotkey | Fungsi | Keterangan |
|:---|:---|:---|
| **`F6`** | Toggle Auto Clicker | Memulai / menghentikan klik otomatis berkala. |
| **`F7`** | Toggle Macro Record | Memulai / menghentikan perekaman mouse & keyboard. |
| **`F8`** | Toggle Macro Play | Memulai / menghentikan pemutaran makro aktif. |
| **`F9`** | **Emergency Stop** | Failsafe darurat: menghentikan semua otomasi & melepas tombol tertahan. |

*(Semua hotkey global dapat kamu ubah tombolnya di tab **Hotkey & Pengaturan**).*

### Shortcut Step Editor
| Shortcut | Fungsi | Keterangan |
|:---|:---|:---|
| **`Ctrl+N`** | Konfigurasi Baru | Membuka dialog penamaan makro baru (opsi salin aksi aktif). |
| **`Ctrl+S`** | Simpan Makro | Menyimpan konfigurasi makro ke file `.json`. |
| **`Ctrl+D`** | Duplikat Step | Menggandakan baris aksi yang sedang dipilih ke bawahnya. |
| **`Delete`** | Hapus Step | Menghapus seluruh baris aksi yang sedang dipilih. |
| **`F5`** | Refresh File | Memuat ulang daftar makro dan menyinkronkan file dari disk. |

---

## Arsitektur & Performa

Makro Studio v2.0 ditulis 100% dalam **Pure Rust** dengan Win32 API native (`windows-sys`) dan GUI immediate-mode (`egui`/`eframe`) untuk ukuran minimal dan latensi ultra-rendah:

1. **Dynamic On-Demand Low-Level Hooking**:
   - Banyak recorder pihak ketiga memasang hook `WH_MOUSE_LL` secara permanen, mencegat ribuan event mouse gaming (1000Hz) per detik dan menyebabkan kursor tersendat (*mouse lag*).
   - Makro Studio hanya memasang hook mouse saat **Record aktif** atau saat **Pilih Lokasi aktif**. Pada kondisi Idle atau Playback, hook mouse 100% dilepas dari sistem operasi (`UnhookWindowsHookEx`), menjamin kursor mouse kamu tetap 100% responsif tanpa beban tambahan.
2. **High-Resolution Multimedia Timer (1 ms Precision)**:
   - Scheduler standar Windows memiliki interval sleep kasar (~15.6 ms).
   - Makro Studio memanggil `winmm.timeBeginPeriod(1)` secara dinamis dan menggunakan algoritma *hybrid interruptible sleep* untuk mencapai akurasi jeda sub-milidetik (< 0.1 ms jitter) tanpa mengorbankan responsivitas tombol stop.
3. **Optimasi Rendering Tabel**:
   - Seluruh kolom tabel menggunakan tata letak ukuran tetap yang dihitung secara efisien, sehingga memuat makro panjang (ratusan step) tidak memicu lag rendering atau freezing pada thread antarmuka.

---

## FAQ

**Q: Apakah Makro Studio aman digunakan untuk game?**
A: Ya. Dengan mengaktifkan opsi **Scan-code mode (Game)**, sinyal input dikirimkan menggunakan hardware scan code asli (`KEYEVENTF_SCANCODE`) seperti keyboard fisik, bukan sekadar virtual key sintetis yang sering diblokir engine game.

**Q: Di mana file makro saya disimpan?**
A: Semua rekaman disimpan dalam format file `.json` transparan di dalam folder [`macros/`](macros/). Kamu bisa menyalin, membagikan, atau mengedit file JSON tersebut kapan saja.

**Q: Mengapa kursor mouse saya tidak ngelag saat aplikasi ini terbuka?**
A: Karena aplikasi menggunakan mekanisme *Dynamic Hooking*. Berbeda dengan software makro biasa, Makro Studio tidak membebani sistem operasi dengan mencegat gerakan mouse saat kamu tidak sedang merekam.

---

<p align="center"><em>“Makro Studio dibuat untuk presisi, keterbacaan, dan kenyamanan otomasi desktop sejati.”</em></p>

---

## License

Proyek ini dilisensikan di bawah lisensi MIT — lihat file [LICENSE](LICENSE) untuk detail lengkap.
