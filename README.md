# QTGMC Portable Deinterlacer

**A Windows x64 video-processing script by VIVAXD** that combines VapourSynth, QTGMC (through `vs-jetpack` / `QTempGaussMC`), FFmpeg, and FFMS2 to deinterlace, inverse-telecine, denoise, resize, and encode video.

## Screenshots

<p align="center">
  <img src="screenshots/Screenshot 1.png" width="48%" />
  <img src="screenshots/Screenshot 4.png" width="48%" />
</p>

<p align="center">
  <img src="screenshots/Screenshot 5.png" width="48%" />
  <img src="screenshots/Screenshot 6.png" width="48%" />
</p>




The script is designed around DVD/digital and VHS workflows. It uses Windows file dialogs to choose input and output files, then guides you through processing options in the console.

> **Platform:** Windows x64. The script uses Windows-specific APIs, PowerShell file dialogs, and bundled `.exe` tools.

## Features

### Video processing

- **QTGMC deinterlacing** using the `QTempGaussMC` interface from `vsdeinterlace`.
- PAL and NTSC workflow selection, with source frame-rate probing and manual override.
- Optional **3:2 pulldown / inverse telecine (IVTC)** using VapourSynth TIVTC (`TFM` and `TDecimate`). IVTC and QTGMC are separate processing paths.
- Optional **denoising** with GPU (BM3DCUDA, DFTTest2) or CPU (BM3D CPU, SangNom) backends, auto-detected at startup. Supports a user-set noise strength (sigma), optional SangNom chroma cleanup, and optional pre-denoise (HaVSFunc + TemporalSoft) before QTGMC.
- Optional trimming by start and end time.
- Playback-speed changes, including reverse playback, with corresponding audio tempo/reverse processing.
- Output frame-rate override.
- x264 encoding with selectable CRF quality.

### VHS and DVD/digital options

- DVD/digital or VHS source workflow.
- VHS blanking crop: when the detected source width is 720 pixels, the script crops 8 pixels from each side.
- Optional masking of tape-switching noise at the bottom of VHS footage with black.
- Aspect-ratio metadata selection when keeping the source resolution.

### Denoising

The script auto-detects available GPU hardware (NVIDIA via `nvidia-smi`, OpenCL via `clinfo`) and presents the installed denoiser plugins:

| Denoiser | Backend | Notes |
|---|---|---|
| BM3DCUDA | GPU (NVIDIA) | Best quality, fastest |
| DFTTest2 | GPU (NVIDIA) | Frequency-domain, good for grain |
| BM3D CPU | CPU | Fallback, no GPU needed |
| SangNom | CPU | Gentle anti-alias / chroma smooth |
| None | — | Skip denoising |

A recommended denoiser is pre-selected based on detected hardware. When a denoiser is active, the script also offers:

- **Noise strength (sigma)** — user-settable, default 2.0.
- **SangNom chroma cleanup** — optional additional chroma smoothing on top of the chosen denoiser.
- **Pre-denoise before QTGMC** — optional HaVSFunc + TemporalSoft pass applied before deinterlacing.

Denoiser selection and parameters are written to the output file's metadata comment.

### Resizing and aspect ratio

The script offers these preset output sizes, plus a custom width and height:

- Source resolution
- PAL square-pixel equivalent: `768×576`
- NTSC square-pixel equivalent: `640×480`
- `960×720`
- `1440×1080`
- `1280×720` or `1920×1080` with stretching
- `1280×720` or `1920×1080` with pillarboxing
- Custom resolution

Resizing uses VapourSynth's `Spline36` resizer. For HD output, the script targets the BT.709 color matrix.

### Audio and output containers

- Detects the first audio stream's sample rate and lets you keep it or choose another rate.
- Supports selecting an audio track or retaining all tracks when multiple tracks are detected.
- Preserves audio by stream copy when possible.
- Re-encodes audio to AAC at 384 kbit/s when trimming, resizing, or changing playback speed.
- Output container choices: MKV, AVI, and MP4.
- Adds processing details to the output file's metadata comment.
- Displays rendering progress with a frame counter; FFmpeg details can optionally be shown.

## Download

Download the portable release archive from the project's **GitHub Releases** page:

**[Open the Releases page](https://github.com/VIVAXD/QTGMC-Portable-deinterlacer-and-scaler-program-by-VIVAXD-x64-For-VHS-DVD-/releases)**

Choose the latest release and download its archive from the release assets.

## Requirements

- **Windows 10 or 11, 64-bit**
- **CPU with AVX2 instruction set support** (Intel 4th-gen Haswell or newer, AMD FX / Zen or newer) — required for QTGMC deinterlacing. The IVTC and scale-only paths may still work on CPUs without AVX2.
- **Optional: NVIDIA GPU with CUDA** — required for BM3DCUDA and DFTTest2 denoisers. CPU-based denoisers (BM3D CPU, SangNom) work without a GPU.

Everything else (Python runtime, VapourSynth, FFmpeg, plugins) is bundled in the portable package. No installation is needed.

## How to use

1. Download the latest release archive.
2. Extract the entire archive, keeping its folder structure intact.
3. Run the `.bat` launcher in the main folder. It starts the bundled Python interpreter from `vapoursynth-portable` and opens `render.py`.
4. In the file dialog, select the source video.
5. Choose the output filename and container (`.mkv`, `.AVI`, or `.mp4`).
6. Answer the console prompts to configure the processing workflow.
7. Review the selected settings and allow the script to render the output.

The script creates a temporary VapourSynth `.vpy` script, pipes frames from `vspipe` into FFmpeg, and removes the temporary script after rendering.

## Processing options

During setup, the script can prompt for:

1. 3:2 pulldown / inverse telecine, when the detected frame rate is a candidate.
2. Source frame-rate override.
3. Playback speed (including reverse).
4. PAL or NTSC handling for non-standard frame rates.
5. QTGMC deinterlacing, where applicable.
6. DVD/digital or VHS source type.
7. VHS blanking crop and bottom-edge noise masking.
8. Optional trim range.
9. Output resolution.
10. Aspect ratio when retaining source resolution.
11. x264 CRF quality.
12. Audio sample rate.
13. Advanced QTGMC parameters.
14. Denoising (auto-detect GPU, select denoiser, set sigma, optional chroma cleanup / pre-denoise).
15. Color-matrix override when the detected matrix appears inconsistent with PAL/NTSC selection.
16. Audio-track selection when multiple tracks are present.
17. Show FFmpeg details (verbose output) during rendering.

### QTGMC advanced parameters

When QTGMC is selected, the script exposes these settings:

| Parameter | Default | Allowed values / purpose |
|---|---:|---|
| `BASIC_TR` | `2` | Integer 0–3; temporal radius for basic motion-compensated binomial blur |
| `SOURCE_MATCH_ITERATIONS` | `2` | Integer 0–3; source-match refinement passes |
| `SOURCE_MATCH_ENHANCE` | `0.5` | Float 0.0–1.0; source-match detail enhancement |
| `SHARPEN_STRENGTH` | `0.05` | Float 0.0–1.0; sharpening strength |
| `FINAL_TR` | `0` | Integer 0–3; temporal radius for final linear blur |
| `BACK_BLEND_MODE` | `NONE` | `NONE`, `PRELIMIT`, `POSTLIMIT`, or `BOTH` |
| `BACK_BLEND_SCALE` | `2` | Float 1.0–10.0; back-blend Gaussian blur scale |
| `LOSSLESS_MODE` | `PRESHARPEN` | `NONE`, `PRESHARPEN`, or `POSTSHARPEN` |

These are the defaults defined in `render.py`; they can be changed in the interactive advanced-settings menu.

## Notes and limitations

- Not all prompts appear for every source. The script skips options that are not applicable based on the detected frame rate, source type, and processing path selected.
- QTGMC is offered for 25 fps (PAL) or 29.97 fps (NTSC) sources. For PAL 25 fps material, you can choose the 25 fps film/animation path or native 50 fps output.
- For 29.97/59.94 fps material, the script asks whether it is 24 fps film/animation telecined to 29.97 fps. If IVTC is selected, it uses TFM + TDecimate to produce 23.976 fps.
- QTGMC and IVTC cannot be used together.
  - IVTC reverses 3:2 pulldown on telecined (originally progressive) content by removing duplicate fields.
  - QTGMC reconstructs progressive frames from truly interlaced content using motion compensation.
  - Telecined material has no genuine interlacing to deinterlace, and interlaced material has no pulldown pattern to reverse.
- Denoising is independent of the deinterlace/IVTC path. It can be applied on its own (scale-only mode) or combined with QTGMC. When combined, the denoiser runs after QTGMC (post-denoise) unless pre-denoise is also enabled.

## Troubleshooting

### The program crashes and the window closes immediately

To pause the program and see the reason for the crash, open `run.bat` with Notepad and remove `REM ` before the `pause` line, then save and run again. The window will stay open after the error so you can read the message.

### QTGMC crashes or the program exits with an "Illegal instruction" error

The QTGMC / QTempGaussMC deinterlacing pipeline uses **AVX2** CPU instructions for SIMD-accelerated motion compensation. Your processor must natively support AVX2 (Intel Haswell / 4th-gen or newer, AMD Excavator / FX or newer, or later).

To verify:

1. Download [CPU-Z](https://www.cpuid.com/softwares/cpu-z.html) (portable, no install needed).
2. Open the **CPU** tab and look at the **Instructions** line.
3. You must see **AVX2** listed. If only AVX (or less) is shown, the CPU cannot run QTGMC.

If your CPU lacks AVX2, QTGMC deinterlacing will not work on this system. The non-QTGMC paths (scale-only, IVTC) may still function.

## Credits and components

This project builds on:

- [VapourSynth](http://www.vapoursynth.com/)
- [vs-jetpack / QTempGaussMC](https://github.com/Jaded-Encoding-Thaumaturgy/vs-jetpack)
- [FFmpeg](https://ffmpeg.org/)
- FFMS2

Author: **VIVAXD**

Archive: https://archive.org/details/@vivaxd  
Contact: VIVAXD@inbox.lv

## License

No license information is specified in the supplied source file. Check with the author before reusing, modifying, or redistributing the code.   
