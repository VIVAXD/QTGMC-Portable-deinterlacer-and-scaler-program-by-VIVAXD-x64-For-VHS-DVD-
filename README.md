# QTGMC Portable Deinterlacer

**A Windows x64 video-processing script by VIVAXD** that combines VapourSynth, QTGMC (through `vs-jetpack` / `QTempGaussMC`), FFmpeg, and FFMS2 to deinterlace, inverse-telecine, resize, and encode video.

## Screenshots

![Screenshot 1](<screenshots/Screenshot 1.png>)

![Screenshot 2](<screenshots/Screenshot 2.png>)

![Screenshot 3](<screenshots/Screenshot 3.png>)

![Screenshot 4](<screenshots/Screenshot 4.png>)

![Screenshot 5](<screenshots/Screenshot 5.png>)

![Screenshot 6](<screenshots/Screenshot 6.png>)




The script is designed around DVD/digital and VHS workflows. It uses Windows file dialogs to choose input and output files, then guides you through processing options in the console.

> **Platform:** Windows x64. The script uses Windows-specific APIs, PowerShell file dialogs, and bundled `.exe` tools.

## Features

### Video processing

- **QTGMC deinterlacing** using the `QTempGaussMC` interface from `vsdeinterlace`.
- PAL and NTSC workflow selection, with source frame-rate probing and manual override.
- Optional **3:2 pulldown / inverse telecine (IVTC)** using VapourSynth TIVTC (`TFM` and `TDecimate`). IVTC and QTGMC are separate processing paths.
- Optional trimming by start and end time.
- Playback-speed changes, including reverse playback, with corresponding audio tempo/reverse processing.
- Output frame-rate override.
- x264 encoding with selectable CRF quality.

### VHS and DVD/digital options

- DVD/digital or VHS source workflow.
- VHS blanking crop: when the detected source width is 720 pixels, the script crops 8 pixels from each side.
- Optional masking of tape-switching noise at the bottom of VHS footage with black.
- Aspect-ratio metadata selection when keeping the source resolution.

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

**[Open the Releases page](../../releases)**

Choose the latest release and download its archive from the release assets.

## Requirements

This is a portable Windows x64 package rather than a standalone `render.py` file. The script expects its supporting runtime and tools to be present alongside it.

The code references the following components:

- VapourSynth portable runtime, including `vspipe.exe`
- VapourSynth `ffms2` source plugin
- `vsdeinterlace` with the `QTempGaussMC` implementation
- `vs-jetpack` / QTempGaussMC components
- FFmpeg (`ffmpeg.exe`)
- FFprobe (`ffprobe.exe`)
- Python package `tqdm`
- The project's `detect.py` helper module
- TIVTC plugin (`TFM` / `TDecimate`) if using inverse telecine

The release archive should retain the folder structure expected by the script, including `vapoursynth-portable`, and the required executable and helper files. The script also checks for an optional `_deps` folder on startup.

### Important

- Run the program on **64-bit Windows**.
- Do not extract or run only `render.py`; it imports `detect` and `vapoursynth` and expects the portable tools and plugins described above.
- TIVTC is needed only for the inverse-telecine option.
- QTGMC processing requires the `vsdeinterlace` / `QTempGaussMC` components.

## How to use

1. Download the latest release archive.
2. Extract the entire archive, keeping its folder structure intact.
3. Run the provided launcher or the intended entry point for the package. If the archive does not include a launcher, run `render.py` using the Python runtime supplied with the portable package.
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
7. VHS bottom-edge noise masking.
8. Optional trim range.
9. Output resolution.
10. Aspect ratio when retaining source resolution.
11. x264 CRF quality.
12. Audio sample rate.
13. Advanced QTGMC parameters.
14. Color-matrix override when the detected matrix appears inconsistent with PAL/NTSC selection.
15. Audio-track selection when multiple tracks are present.
16. Verbose FFmpeg output.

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

- The input dialog's listed extensions are AVI, MKV, MP4, M2TS, MPG, and MPEG.
- QTGMC is offered for the supported undoubled PAL/NTSC source-rate paths in the script. For PAL 25 fps material, the prompt lets you choose the 25 fps film/animation path or native 50 fps output.
- For candidate 29.97/59.94 fps material, the script asks whether the source is 24 fps film/animation telecined to 29.97 fps. If IVTC is selected, it uses TFM followed by TDecimate to produce 23.976 fps.
- The script does not select QTGMC and IVTC together.
- The generated QTGMC VapourSynth script calls `.deinterlace(..., tff=True)`.
- The source code shown identifies `render.py` as version **9.4**.

## Troubleshooting

### The program says `No module named detect`

Make sure `detect.py` is included in the extracted package and is in the same directory as `render.py`.

### VapourSynth or `vspipe.exe` cannot be found

Check that the `vapoursynth-portable` folder is present next to `render.py` and that the archive was fully extracted.

### Inverse telecine is unavailable

Install/include the VapourSynth TIVTC plugin providing `TFM` and `TDecimate`, or rerun and do not select the inverse-telecine workflow.

### A required FFmpeg executable is missing

Check that `ffmpeg.exe` and `ffprobe.exe` are present in the package location expected by the script.

## Credits and components

This project builds on:

- [VapourSynth](http://www.vapoursynth.com/)
- [vs-jetpack / QTempGaussMC](https://github.com/)
- [FFmpeg](https://ffmpeg.org/)
- FFMS2

Author: **VIVAXD**

Archive: https://archive.org/details/@vivaxd  
Contact: VIVAXD@inbox.lv

## License

No license information is specified in the supplied source file. Check with the author before reusing, modifying, or redistributing the code.
