
#                            render.py - Portable QTGMC Deinterlacer (x64 only)
# Author: VIVAXD
# Archive: https://archive.org/details/@vivaxd
# Email: VIVAXD@inbox.lv
#
# Built on:
#   - VapourSynth (vapoursynth.com)
#   - vs-jetpack / QTempGaussMC (QTGMC port)
#   - FFmpeg (ffmpeg.org)
#   - ffms2 (source demuxer)

import subprocess, re, os, tempfile, sys, shutil, math, threading, itertools, time, ctypes

# -- Helper: set console color without flicker -------------------
def _set_console_color(attr):
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    kernel32.SetConsoleTextAttribute(handle, attr)  

# -- Portable bootstrap: ensure dependencies exist ------------------
PORTABLE_ROOT = os.path.dirname(os.path.abspath(__file__))
VS_ROOT       = os.path.join(PORTABLE_ROOT, "vapoursynth-portable")
DEPS_DIR      = os.path.join(PORTABLE_ROOT, "_deps")

def _ensure_deps():
    """Copy missing files from _deps/ into the portable tree (first run only)."""
    if not os.path.isdir(DEPS_DIR):
        return

_ensure_deps()
# -------------------------------------------------------------------

# -- Native file dialogs via PowerShell (no tkinter, no ctypes) ------
def _file_dialog(title, filter_str, save=False, initial_file=None):
    dlg_type = "SaveFileDialog" if save else "OpenFileDialog"
    parts = [p for p in filter_str.split("\0") if p]
    wf_filter = "|".join(parts)
    ps = f'Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.{dlg_type}; $d.Title = "{title}"; $d.Filter = "{wf_filter}"'
    if initial_file:
        ps += f'; $d.FileName = "{initial_file}"'
    ps += '; if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }'
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True, text=True
    )
    path = result.stdout.strip()
    return path if path else None
# -------------------------------------------------------------------

# -- Detects any helper files outside of this file (detect.py) ------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import detect

# -------------------------------------------------------------------

import vapoursynth as vs
from tqdm import tqdm

sys.stdout.reconfigure(encoding='utf-8')

os.chdir(os.path.dirname(os.path.abspath(__file__)))

_set_console_color(13)
print("=" * 41)
print("|QTGMC Portable Deinterlacer and Scaler |")
print("|by VIVAXD       v9.3                   |")
print("|https://archive.org/details/@vivaxd    |")
print("=" * 41)
_set_console_color(2)
print()
_set_console_color(6)
print("Select your source file in the pop-up window:")
_set_console_color(2)

CLS = '--no-cls' not in sys.argv

# -- Spinner progress indicator -------------------------------------
def _spinner(msg):
    """Spinner appears until importing source file is complete."""
    stop = threading.Event()
    def _spin():
        for c in itertools.cycle('|/-\\'):
            if stop.is_set():
                print('\r' + ' ' * (len(msg) + 2) + '\r', end='', flush=True)
                break
            print(f'\r{c} {msg}', end='', flush=True)
            time.sleep(0.1)
    t = threading.Thread(target=_spin, daemon=True)
    t.start()
    def _stop():
        stop.set()
        t.join()
    return _stop

# -- Helper: safe atempo chain (FFmpeg limit 0.5-2.0 per filter) ----
def _build_atempo(factor):
    if abs(factor - 1.0) < 1e-6:
        return None
    parts = []
    remaining = factor
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.8f}")
    return ",".join(parts) 

# ============================================================
#  QTGMC SETTINGS - "Preserve Source Fidelity" Profile
# ============================================================
BASIC_TR = 2
SOURCE_MATCH_ITERATIONS = 3
SOURCE_MATCH_ENHANCE = 0.0
SHARPEN_STRENGTH = 0.05
FINAL_TR = 0
BACK_BLEND_MODE = "BOTH"
BACK_BLEND_SCALE = 2
LOSSLESS_MODE = "PRESHARPEN"
# ============================================================

# -- File dialogs -----------------------------------------
SOURCE = _file_dialog(
    "Select input video",
    "Video files\0*.avi;*.mkv;*.mp4;*.m2ts;*.mpg;*.mpeg\0All files\0*.*\0"
)
if not SOURCE:
    sys.exit("No file selected.")
_set_console_color(4)
print(f"Source: {os.path.basename(SOURCE)}")
_set_console_color(14)
print("\nSelect output directory and the container type (.mkv/.AVI/.mp4):")
_set_console_color(2)

OUTPUT = _file_dialog(
    "Save output as",
    "MKV\0*.mkv\0AVI\0*.AVI\0MP4\0*.mp4\0",
    save=True,
    initial_file=os.path.basename(SOURCE).rsplit(".", 1)[0] + "_output.mkv"
)
if not OUTPUT:
    sys.exit("No output path selected.")
_set_console_color(12)
print(f"Output: {OUTPUT}")
print()
_set_console_color(15)
print("=" * 41)
print("  Settings you will be asked to configure:")
print("=" * 41)
print("  1.  3:2 pulldown / inverse telecine (if applicable)")
print("  2.  Source framerate (auto-detected, confirm/override)")
print("  3.  Playback speed (default 1.0x)")
print("  4.  PAL vs NTSC (auto-detected, confirm/override)")
print("  5.  Deinterlace with QTGMC (if interlaced source)")
print("  6.  Source type: DVD/digital or VHS")
print("  7.  VHS blanking crop (if VHS)")
print("  8.  Trim video (optional)")
print("  9.  Output resolution")
print(" 10. Aspect ratio (if keeping source resolution)")
print(" 11. Video quality / CRF (default 18)")
print(" 12. Audio sample rate (auto-detected, confirm/override)")
print(" 13. QTGMC advanced settings (if deinterlacing)")
print(" 14. Color matrix (auto-detected, confirm/override)")
print(" 15. Audio track selection (if multiple tracks)")
print(" 16. Show ffmpeg details (verbose output)")
print("=" * 41)
_set_console_color(2)
print()

# -- Probe source stream and determine its native frame rate ---------
stream_info = detect.probe_video_stream(SOURCE)
probed = detect.probe_framerate(SOURCE)
if probed:
    src_fpsnum, src_fpsden = probed
else:
    src_fpsnum, src_fpsden = 25, 1
    print("Could not probe framerate, assuming PAL 25 fps.")

src_fps = src_fpsnum / src_fpsden
native_fpsnum, native_fpsden = src_fpsnum, src_fpsden
if src_fpsden == 1001:
    fps_label = "NTSC"
elif src_fpsnum in (25, 50):
    fps_label = "PAL"
else:
    fps_label = ""
print(f"Detected source framerate: {src_fpsnum}/{src_fpsden} ({src_fps:.3f} fps) [{fps_label}]")
if stream_info:
    print(f"  Video stream: {stream_info.get('width', '?')}x{stream_info.get('height', '?')}, field order: {stream_info.get('field_order', 'unknown')}")

# -- Detect / select 3:2 pulldown ------------------------------------
has_pulldown = False
is_candidate_pulldown = (src_fpsnum, src_fpsden) in ((30000, 1001), (60000, 1001))

if is_candidate_pulldown:
    detected_pd = detect.detect_pulldown(SOURCE)
    if detected_pd:
        print("  Metadata suggests film-origin material, but cadence still needs confirmation.")
    rate_note = "59.94 (field rate)" if (src_fpsnum, src_fpsden) == (60000, 1001) else "29.97"
    print("\n[1] 3:2 pulldown / inverse telecine")
    pd_input = input(f"Is this 24fps film/animation telecined to 29.97fps? (probed as {rate_note}) (y/n) [y]: ").strip().lower()
    has_pulldown = (pd_input != "n")
    if has_pulldown:
        src_fpsnum, src_fpsden = 30000, 1001
        native_fpsnum, native_fpsden = 30000, 1001
        src_fps = src_fpsnum / src_fpsden
        print("  Inverse telecine selected: source forced to 29.97 fps -> TFM + TDecimate -> 23.976 fps.")

# -- Framerate override ---------------------------------------------
print("\n[2] Source framerate")
fps_override_input = input(f"  Override output framerate? (Enter=automatic, or type N/D, e.g. 30000/1001): ").strip()
if fps_override_input:
    try:
        if "/" in fps_override_input:
            ov_num, ov_den = fps_override_input.split("/")
            ov_num, ov_den = int(ov_num), int(ov_den)
        else:
            ov_num, ov_den = int(float(fps_override_input)), 1
        if ov_den > 0 and ov_num > 0:
            output_override = (ov_num, ov_den)
            print(f"  Output framerate override: {ov_num}/{ov_den} ({ov_num / ov_den:.3f} fps)")
        else:
            output_override = None
            print("  Invalid framerate, using automatic output rate.")
    except ValueError:
        output_override = None
        print("  Invalid format, using automatic output rate.")
else:
    output_override = None

# -- Speed change (keeps A/V sync) ---------------------------------
print("\n[3] Playback speed")
speed_input = input("Change playback speed? (Enter=1.0, e.g. 1.25 = faster, 0.8 = slower, negative = reverse): ").strip()
try:
    speed_factor = float(speed_input) if speed_input else 1.0
except ValueError:
    speed_factor = 1.0
    print("  Invalid speed factor, using 1.0x")

adjust_fps_meta = False
if abs(speed_factor - 1.0) > 1e-6:
    direction = "reverse + " if speed_factor < 0 else ""
    print(f"  Playback speed set to {direction}{abs(speed_factor):.4f}x (audio will be tempo-matched)")
    print()
    meta_input = input("  Also adjust container FPS metadata to match new speed? (y/n) [y]: ").strip().lower()
    adjust_fps_meta = (meta_input != "n")
    if adjust_fps_meta:
        print("  Container FPS metadata will be scaled by the speed factor.")
    else:
        print("  Container FPS metadata will stay at the pre-speed rate.")
else:
    speed_factor = 1.0

# Determine PAL vs NTSC
is_undoubled_pal = (src_fpsnum == 25 and src_fpsden == 1)
is_undoubled_ntsc = (src_fpsnum == 30000 and src_fpsden == 1001)
is_doubled_pal = (src_fpsnum == 50 and src_fpsden == 1)
is_doubled_ntsc = (src_fpsnum == 60000 and src_fpsden == 1001)

if is_undoubled_pal or is_doubled_pal:
    is_pal = True
elif is_undoubled_ntsc or is_doubled_ntsc:
    is_pal = False
elif has_pulldown:
    is_pal = False
else:
    print(f"  Non-standard framerate ({src_fpsnum}/{src_fpsden}).")
    print("\n[4] PAL vs NTSC")
    pal_ntsc_input = input("  Treat as PAL or NTSC? (p/n) [p]: ").strip().lower()
    is_pal = (pal_ntsc_input != "n")
    print(f"  Using {'PAL' if is_pal else 'NTSC'} settings.")

# -- Deinterlace prompt -------------------------------------
do_qtgmc = False
is_pal_25 = False
if has_pulldown:
    pass
elif is_undoubled_pal or is_undoubled_ntsc:
    print("\n[5] Deinterlace with QTGMC")
    qtgmc_input = input("Deinterlace with QTGMC? (y/n) [y]: ").strip().lower()
    do_qtgmc = qtgmc_input != "n"
    if do_qtgmc and is_undoubled_pal:
        pal25_input = input("  25fps film/animation (y) or native 50fps (n)? [y(Enter)/n]: ").strip().lower()
        is_pal_25 = (pal25_input != "n")

if has_pulldown and do_qtgmc:
    raise RuntimeError("Choose either inverse telecine or QTGMC, not both.")

field_order = (stream_info or {}).get("field_order", "")
ivtc_order = 0 if str(field_order).lower().startswith("b") else 1

# -- Source type: DVD or VHS ---------------------------------
print("\n[6] Select source type")
src_type_input = input("Is the source a DVD/other (y) or a VHS tape (n)? [y(Enter)/n]: ").strip().lower()
is_vhs = src_type_input == "n"
if not is_vhs:
    print("  DVD/digital mode: no cropping.")

vhs_crop_lr = 0
vhs_mask_bottom = 0

if is_vhs:
    _dim = subprocess.run(
        [os.path.join(PORTABLE_ROOT, "ffprobe.exe"), "-v", "quiet",
         "-select_streams", "v:0",
         "-show_entries", "stream=width,height",
         "-of", "csv=p=0", SOURCE],
        capture_output=True, text=True
    )
    _wh = _dim.stdout.strip().split(",")
    actual_w, actual_h = int(_wh[0]), int(_wh[1])

    if actual_w != 720:
        print(f"  Source is already square ({actual_w}x{actual_h}) - no blanking lines to remove. Cropping would break the 4:3 aspect ratio.")
    else:
        vhs_crop_lr = 8
        if is_pal:
            print("  VHS mode: will crop 8px left + 8px right (Rec.601 blanking). Output: 704x576, PAR 12:11")
        else:
            print("  VHS mode: will crop 8px left + 8px right (Rec.601 blanking). Output: 704x480, PAR 10:11")

    print("\n[7] VHS blanking crop")
    keep_noise = input("Keep tape switching noise at the bottom? (y,Enter=keep, n=replace with black) [y/n]: ").strip().lower()
    if keep_noise == "n":
        try:
            noise_lines = int(input("  How many lines to remove at bottom? [8 default]: ").strip() or "8")
            vhs_mask_bottom = max(0, noise_lines)
        except ValueError:
            vhs_mask_bottom = 8
        if vhs_mask_bottom > 0:
            print(f"  Will mask bottom {vhs_mask_bottom} lines with black.")
        else:
            print("  No lines will be masked.")

# -- Derived settings -------------------------------------
if is_pal:
    src_w, src_h = 720, 576
else:
    src_w, src_h = 720, 480

if do_qtgmc:
    if is_pal_25:
        dbl_fpsnum = src_fpsnum
        dbl_fpsden = src_fpsden
    else:
        dbl_fpsnum = src_fpsnum * 2
        dbl_fpsden = src_fpsden
else:
    dbl_fpsnum = src_fpsnum
    dbl_fpsden = src_fpsden

# Open source early to know actual duration for trim prompt
core = vs.core
if has_pulldown and not hasattr(core, "tivtc"):
    sys.exit("Inverse telecine was selected, but the VapourSynth TIVTC plugin is not available. Install TIVTC (TFM/TDecimate), or rerun and select non-pulldown input.")
print()
_stop = _spinner("Loading source...")
clip = core.ffms2.Source(source=SOURCE, fpsnum=src_fpsnum, fpsden=src_fpsden, cache=False)
_stop()

# -- Auto-detect source color matrix ----------------------
src_matrix = clip.get_frame(0).props.get("_Matrix", None)
if src_matrix == 1:
    matrix_in = "709"
    matrix_detected = "BT.709 (HD Rec.709)"
elif src_matrix == 5:
    matrix_in = "470bg"
    matrix_detected = "BT.470BG (PAL)"
elif src_matrix == 6:
    ff_matrix = detect.probe_color_matrix(SOURCE)
    if ff_matrix == "470bg":
        matrix_in = "470bg"
        matrix_detected = "BT.470BG (PAL)"
    else:
        matrix_in = "170m"
        matrix_detected = "SMPTE 170M (NTSC)"
else:
    ff_matrix = detect.probe_color_matrix(SOURCE)
    if ff_matrix == "709":
        matrix_in = "709"
        matrix_detected = "BT.709 (HD Rec.709)"
    elif ff_matrix == "170m":
        matrix_in = "170m"
        matrix_detected = "SMPTE 170M (NTSC)"
    elif ff_matrix == "470bg":
        matrix_in = "470bg"
        matrix_detected = "BT.470BG (PAL)"
    else:
        matrix_in = "470bg" if is_pal else "170m"
        matrix_detected = f"not detected, assumed {'BT.470BG' if is_pal else 'SMPTE 170M'} from {'PAL' if is_pal else 'NTSC'}"

print(f"  Source color matrix: {matrix_detected}")
if is_pal and matrix_in == "170m":
    print("\n[14] Color matrix")
    print("  [WARNING] PAL source tagged with NTSC matrix - likely a mislabel. Consider overriding to 470bg.")
    matrix_override = input("   Override to 470bg (PAL)? [y(Enter)/n]: ").strip().lower()
    if matrix_override != "n":
        matrix_in = "470bg"
        print("  Color matrix overridden to: 470bg")
elif not is_pal and matrix_in == "470bg":
    print("\n[14] Color matrix")
    print("  [WARNING] NTSC source tagged with PAL matrix - likely a mislabel. Consider overriding to 170m.")
    matrix_override = input("   Override to 170m (NTSC)? [y(Enter)/n]: ").strip().lower()
    if matrix_override != "n":
        matrix_in = "170m"
        print("  Color matrix overridden to: 170m")

src_fps = src_fpsnum / src_fpsden
duration_s = clip.num_frames / src_fps

# -- Trim prompt -------------------------------------------
print("\n[8] Trim video")
trim_input = input("Trim? (y/n(Enter)): ").strip().lower()
do_trim = trim_input == "y"
trim_first = 0
trim_last = None

if do_trim:
    def _parse_time(s):
        parts = s.strip().split(':')
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])

    mm, ss = divmod(int(duration_s), 60)
    print(f"Video duration: {mm}:{ss:02d} ({duration_s:.2f}s)")
    start_s = _parse_time(input("Start (MM:SS or SS): "))
    end_s   = _parse_time(input("End   (MM:SS or SS): "))

    if end_s <= start_s:
        print("End must be after start. Skipping trim.")
        do_trim = False
    else:
        trim_start_s = start_s
        trim_end_s = end_s
        print(f"Trimming: {start_s:.2f}s -> {end_s:.2f}s")

if do_trim:
    trim_first = int(math.floor(trim_start_s * src_fps))
    trim_last  = int(math.ceil(trim_end_s * src_fps)) - 1

# Output frame rate follows the actual temporal processing performed.
if has_pulldown:
    out_fpsnum, out_fpsden = 24000, 1001
elif do_qtgmc:
    out_fpsnum, out_fpsden = dbl_fpsnum, dbl_fpsden
else:
    out_fpsnum, out_fpsden = src_fpsnum, src_fpsden
if output_override:
    out_fpsnum, out_fpsden = output_override

# Apply speed factor to container FPS metadata if requested
if adjust_fps_meta and abs(speed_factor - 1.0) > 1e-6:
    out_fpsnum = int(round(out_fpsnum * speed_factor))

# -- Output resolution ------------------------------------
_set_console_color(11)
sq_w, sq_h = (768, 576) if is_pal else (640, 480)
print("\n[9] Output resolution")
print("Select output resolution (It is strongly recommended to upscale the video to 720p or 1080p for YouTube):")
print()
print(f"  1) {clip.width}x{clip.height}  (Leave source. Option to edit only the DAR metadata flag to change displayed aspect ratio.)")
print(f"  2) {sq_w}x{sq_h}  (Square equivalent)")
print("  3) 960x720  (720p)")
print("  4) 1440x1080 (1080p)")
print("  5) 1280x720  (720p 16:9, 4:3 will stretch)")
print("  6) 1920x1080 (1080p 16:9, 4:3 will stretch)")
print("  7) 1280x720  (720p 16:9, Pillarboxed with black bars)")
print("  8) 1920x1080 (1080p 16:9, Pillarboxed with black bars)")
print("  9) Custom (enter your own WxH)")
res_choice = input("Choice [1(Enter)/2/3/4/5/6/7/8/9]: ").strip()
do_letterbox = False
do_stretch = False
if res_choice == "2":
    out_w, out_h = sq_w, sq_h
    do_scale = True
elif res_choice == "3":
    out_w, out_h = 960, 720
    do_scale = True
elif res_choice == "4":
    out_w, out_h = 1440, 1080
    do_scale = True
elif res_choice == "5":
    out_w, out_h = 1280, 720
    do_scale = True
    do_stretch = True
elif res_choice == "6":
    out_w, out_h = 1920, 1080
    do_scale = True
    do_stretch = True
elif res_choice == "7":
    out_w, out_h = 1280, 720
    do_scale = True
    do_letterbox = True
elif res_choice == "8":
    out_w, out_h = 1920, 1080
    do_scale = True
    do_letterbox = True
elif res_choice == "9":
    custom_res = input("Enter custom resolution (WxH, e.g. 1280x960): ").strip()
    parts = custom_res.lower().replace(" ", "").split("x")
    if len(parts) == 2:
        try:
            out_w, out_h = int(parts[0]), int(parts[1])
            if out_w < 2 or out_h < 2:
                print("Resolution too small. Defaulting to source.")
                out_w, out_h = src_w, src_h
                do_scale = False
            else:
                do_scale = True
        except ValueError:
            print("Invalid format. Defaulting to source.")
            out_w, out_h = src_w, src_h
            do_scale = False
    else:
        print("Invalid format (use WxH). Defaulting to source.")
        out_w, out_h = src_w, src_h
        do_scale = False
else:
    out_w, out_h = src_w, src_h
    do_scale = False
    do_letterbox = False
    do_stretch = False
    
_set_console_color(2)

# -- Aspect ratio (applies to source-resolution output) ----
src_ar = detect.probe_aspect_ratio(SOURCE)
aspect_ratio = src_ar if src_ar else "4:3"
if not do_scale:
    print("\n[10] Aspect ratio")
    if src_ar:
        print(f"  Source aspect ratio: {src_ar}")
    else:
        print(f"  Source aspect ratio: undetected")
    alt_ar = "16:9" if aspect_ratio == "4:3" else "4:3"
    ar_input = input(f"  Use {aspect_ratio} or change to {alt_ar}, or custom? [y(Enter)/n]: ").strip().lower()
    if ar_input == "n":
        ar16_input = input(f"  Use {alt_ar}? [y/n]: ").strip().lower()
        if ar16_input != "n":
            aspect_ratio = alt_ar
        else:
            aspect_ratio = input("  Enter custom aspect ratio (for example 1.85(Ghibli), 5:3(15:9) or 8:5(16:10): ").strip()

# -- Rendering quality (x264 CRF) ---------------------------
print("\n[11] Video quality / CRF")
print("Select rendering quality (x264 CRF - lower = better quality, larger file):")
print("  1) 18  (Visually lossless - default, largest file, slowest encode)")
print("  2) 20  (High quality - good for archival)")
print("  3) 22  (Good quality - HandBrake default)")
print("  4) 25  (Web quality - smaller file)")
print("  5) 28  (Low quality - smallest file, visible artifacts)")
print("  6) Custom (enter CRF value, 0-51)")
while True:
    crf_choice = input("Choice [1(Enter)]: ").strip()
    if crf_choice == "2":
        crf_value = 20
        break
    elif crf_choice == "3":
        crf_value = 22
        break
    elif crf_choice == "4":
        crf_value = 25
        break
    elif crf_choice == "5":
        crf_value = 28
        break
    elif crf_choice == "6":
        try:
            crf_value = int(input("  Enter CRF (0-51) [18]: ").strip() or "18")
            crf_value = max(0, min(51, crf_value))
        except ValueError:
            print("  Invalid number, try again.")
            continue
        break
    elif crf_choice == "1" or crf_choice == "":
        crf_value = 18
        break
    else:
        print(f"  \"{crf_choice}\" is not a valid choice (1-6). If you want a custom value, select option 6.")

print(f"  Selected quality: CRF {crf_value}")

# -- Audio sample rate ------------------------------------------
print("\n[12] Audio sample rate")
_sr = subprocess.run(
    [os.path.join(PORTABLE_ROOT, "ffprobe.exe"), "-v", "quiet",
     "-select_streams", "a:0",
     "-show_entries", "stream=sample_rate",
     "-of", "csv=p=0", SOURCE],
    capture_output=True, text=True
)
_sr_val = _sr.stdout.strip()
if _sr_val and _sr_val.isdigit():
    detected_sr = int(_sr_val)
else:
    detected_sr = 48000
    print(f"  Could not detect audio sample rate, defaulting to 48000 Hz.")

print(f"Detected audio sample rate: {detected_sr} Hz")
while True:
    sr_confirm = input("Keep it at that? (y/n) [y]: ").strip().lower()
    if sr_confirm == "n":
        print("  Available options:")
        print("    1) 44100 Hz  (CD quality)")
        print("    2) 48000 Hz  (DVD/Blu-ray standard)")
        print("    3) 88200 Hz  (Hi-res)")
        print("    4) 96000 Hz  (Hi-res)")
        print("    5) Custom")
        while True:
            sr_choice = input("Choice [1(Enter)]: ").strip()
            if sr_choice == "2":
                audio_sample_rate = 48000
                break
            elif sr_choice == "3":
                audio_sample_rate = 88200
                break
            elif sr_choice == "4":
                audio_sample_rate = 96000
                break
            elif sr_choice == "5":
                while True:
                    try:
                        audio_sample_rate = int(input("  Enter sample rate (22050-192000) [48000]: ").strip() or "48000")
                        audio_sample_rate = max(22050, min(192000, audio_sample_rate))
                        break
                    except ValueError:
                        print("  Invalid number, try again.")
                break
            elif sr_choice == "1" or sr_choice == "":
                audio_sample_rate = 44100
                break
            else:
                print(f"  \"{sr_choice}\" is not a valid choice (1-5). If you want a custom value, select option 5.")
        break
    else:
        audio_sample_rate = detected_sr
        break

print(f"  Audio sample rate: {audio_sample_rate} Hz")

# -- QTGMC advanced settings (only when deinterlacing) ----------
_set_console_color(3)
if do_qtgmc:
    while True:
        print("\n[13] QTGMC advanced settings")
        print("QTGMC \"Preserve Source Fidelity\" settings:")
        print(f"  1) BASIC_TR                 = {BASIC_TR}")
        print(f"  2) SOURCE_MATCH_ITERATIONS  = {SOURCE_MATCH_ITERATIONS}")
        print(f"  3) SOURCE_MATCH_ENHANCE     = {SOURCE_MATCH_ENHANCE}")
        print(f"  4) SHARPEN_STRENGTH         = {SHARPEN_STRENGTH}")
        print(f"  5) FINAL_TR                 = {FINAL_TR}")
        print(f"  6) BACK_BLEND_MODE          = {BACK_BLEND_MODE}")
        print(f"  7) BACK_BLEND_SCALE         = {BACK_BLEND_SCALE}")
        print(f"  8) LOSSLESS_MODE            = {LOSSLESS_MODE}")
        print("  0) Done / keep current values")
        choice = input("Choice [0]: ").strip() or "0"

        if choice == "0":
            break
        elif choice == "1":
            try:
                BASIC_TR = int(input(f"  New BASIC_TR [{BASIC_TR}]: ").strip() or BASIC_TR)
            except ValueError:
                print("  Invalid integer, keeping current value.")
        elif choice == "2":
            try:
                SOURCE_MATCH_ITERATIONS = int(input(f"  New SOURCE_MATCH_ITERATIONS [{SOURCE_MATCH_ITERATIONS}]: ").strip() or SOURCE_MATCH_ITERATIONS)
            except ValueError:
                print("  Invalid integer, keeping current value.")
        elif choice == "3":
            try:
                SOURCE_MATCH_ENHANCE = float(input(f"  New SOURCE_MATCH_ENHANCE [{SOURCE_MATCH_ENHANCE}]: ").strip() or SOURCE_MATCH_ENHANCE)
            except ValueError:
                print("  Invalid number, keeping current value.")
        elif choice == "4":
            try:
                SHARPEN_STRENGTH = float(input(f"  New SHARPEN_STRENGTH [{SHARPEN_STRENGTH}]: ").strip() or SHARPEN_STRENGTH)
            except ValueError:
                print("  Invalid number, keeping current value.")
        elif choice == "5":
            try:
                FINAL_TR = int(input(f"  New FINAL_TR [{FINAL_TR}]: ").strip() or FINAL_TR)
            except ValueError:
                print("  Invalid integer, keeping current value.")
        elif choice == "6":
            print("  Valid values: NONE, PRELIMIT, POSTLIMIT, BOTH")
            new_val = input(f"  New BACK_BLEND_MODE [{BACK_BLEND_MODE}]: ").strip().upper()
            if new_val in ("NONE", "PRELIMIT", "POSTLIMIT", "BOTH"):
                BACK_BLEND_MODE = new_val
            elif new_val:
                print("  Invalid value, keeping current.")
        elif choice == "7":
            try:
                BACK_BLEND_SCALE = int(input(f"  New BACK_BLEND_SCALE [{BACK_BLEND_SCALE}]: ").strip() or BACK_BLEND_SCALE)
            except ValueError:
                print("  Invalid integer, keeping current value.")
        elif choice == "8":
            print("  Valid values: NONE, PRESHARPEN, POSTSHARPEN")
            new_val = input(f"  New LOSSLESS_MODE [{LOSSLESS_MODE}]: ").strip().upper()
            if new_val in ("NONE", "PRESHARPEN", "POSTSHARPEN"):
                LOSSLESS_MODE = new_val
            elif new_val:
                print("  Invalid value, keeping current.")
        else:
            print("  Invalid choice.")
_set_console_color(2)

# -- Color matrix conversion decision -----------------------
needs_709 = out_h >= 720
matrix_out = "709" if needs_709 else matrix_in
do_matrix_convert = (matrix_in != matrix_out)

if do_scale and do_matrix_convert:
    print(f"\n  [INFO] Output is HD ({out_h} lines) - converting color matrix: {matrix_detected} -> BT.709")
elif do_scale and not do_matrix_convert and matrix_in == "709":
    print(f"\n  [INFO] Output is HD ({out_h} lines) - source already BT.709, no conversion needed.")
elif do_scale and not do_matrix_convert:
    print(f"\n  [INFO] Output is SD ({out_h} lines) - keeping source matrix ({matrix_detected}), no conversion.")

if do_scale:
    print("Note: PCM audio will be converted to AAC 384k for MP4/YouTube compatibility.")

# -- Audio track selection ---------------------------------
audio_tracks = detect.list_audio_tracks(SOURCE)
audio_map_index = 0
audio_choice = 0
audio_all = False
if len(audio_tracks) > 1:
    print("\n[15] Audio track selection")
    print("Audio tracks:")
    for i, (idx, codec, lang, title) in enumerate(audio_tracks):
        label = f"{lang}, {title}" if title else lang
        print(f"  {i+1}) Track {idx} ({codec}, {label})")
    print(f"  {len(audio_tracks)+1}) All (keep original tracks)")
    try:
        audio_choice = input(f"Select audio track(s) [{len(audio_tracks)+1}]: ").strip() or str(len(audio_tracks) + 1)
        if audio_choice.lower() == "all" or int(audio_choice) == len(audio_tracks) + 1:
            audio_all = True
        else:
            audio_choice = int(audio_choice)
            if not (1 <= audio_choice <= len(audio_tracks)):
                print("  Invalid selection, using track 1.")
                audio_choice = 1
            audio_map_index = audio_choice - 1
    except ValueError:
        if audio_choice.lower() == "all":
            audio_all = True
        else:
            print("  Invalid input, using track 1.")
            audio_choice = 1
            audio_map_index = 0

    if audio_all:
        if OUTPUT.lower().endswith(".mkv"):
            print("  [OK] MKV supports multiple audio tracks.")
        elif OUTPUT.lower().endswith(".mp4"):
            print("  [WARNING] MP4 supports multiple tracks but only AAC/AC3/Opus. Other codecs will be dropped.")
        else:
            print("  [WARNING] AVI does not reliably support multiple audio tracks. Consider MKV.")

selected_audio_label = "All tracks" if audio_all else ""
if audio_tracks and len(audio_tracks) > 1 and not audio_all:
    t = audio_tracks[audio_map_index]
    selected_audio_label = f"{t[2]}, {t[3]}" if t[3] else t[2]
audio_str = f" | Audio: {selected_audio_label}" if selected_audio_label else ""
print("\n[16] Show ffmpeg details")
verbose_input = input("Show ffmpeg details while rendering (scroll)? [y(Enter)/n]: ").strip().lower()
print()
verbose = verbose_input != "n"

# Validate trim bounds against actual frame count
if do_trim:
    if trim_first < 0:
        trim_first = 0
    if trim_last >= clip.num_frames:
        trim_last = clip.num_frames - 1
    if trim_first > trim_last:
        print("Trim range is invalid for this source. Skipping trim.")
        do_trim = False
    else:
        trim_start_s = trim_first / src_fps
        trim_end_s = (trim_last + 1) / src_fps
        print(f"Trim frames: {trim_first}-{trim_last} ({trim_last - trim_first + 1} frames)")

source_frame_total = (trim_last - trim_first + 1 if do_trim else clip.num_frames)
if do_qtgmc and not is_pal_25:
    total = source_frame_total * 2
elif has_pulldown:
    total = int(round(source_frame_total * 4 / 5))
else:
    total = source_frame_total

# Warn if source doesn't match expected storage dimensions
if is_pal:
    valid_dims = {(720, 576), (768, 576)}
else:
    valid_dims = {(720, 480), (640, 480)}

if (clip.width, clip.height) not in valid_dims:
    print(f"\n[WARNING] Source is {clip.width}x{clip.height}, expected one of {valid_dims} ({'PAL' if is_pal else 'NTSC'}).")
    print("  It is preferred to use PAL (5:4) or NTSC (3:2), both of which use anamorphic stretching of pixels via metadata to achieve a 4:3 aspect ratio.")
    print("  The video will be scaled to your chosen aspect ratio and resolution.")
    warn_input = input("  Continue anyway? [y/n]: ").strip().lower()
    if warn_input == "n":
        sys.exit("Aborted.")

# Convert output framerate to decimal for display
out_fps = out_fpsnum / out_fpsden
if has_pulldown:
    mode_label = "IVTC + Scale" if do_scale else "IVTC"
elif do_qtgmc:
    mode_label = "QTGMC + Scale" if do_scale else "QTGMC"
else:
    mode_label = "Scale Only"
src_label = "VHS" if is_vhs else "DVD"

speed_str = f" | Speed {speed_factor:.3f}x" if abs(speed_factor - 1.0) > 1e-6 else ""
print(f"Mode: {mode_label} | {'PAL' if is_pal else 'NTSC'} ({src_label}) | Output: {out_w}x{out_h} @ {out_fps:.3f} fps | CRF {crf_value}{speed_str} | AR {aspect_ratio} -> {OUTPUT}")
# ----------------------------------------------------------

# -- Build vpy content ------------------------------------
if do_letterbox:
    lb_h = out_h
    lb_w = int(lb_h * 4 / 3)
    lb_pad = (out_w - lb_w) // 2

def _vhs_crop_lines():
    lines = ""
    if vhs_crop_lr > 0:
        lines += f"clip = core.std.Crop(clip, left={vhs_crop_lr}, right={vhs_crop_lr})\n"
    if vhs_mask_bottom > 0:
        lines += f"clip = core.std.Crop(clip, bottom={vhs_mask_bottom})\n"
        lines += f"clip = core.std.AddBorders(clip, bottom={vhs_mask_bottom}, color=[16, 128, 128])\n"
    return lines

def _matrix_args():
    if do_matrix_convert:
        return f', matrix_in_s="{matrix_in}", matrix_s="{matrix_out}"'
    return ""

def _resize_lines():
    if not do_scale:
        return ""
    ma = _matrix_args()
    if is_vhs:
        if do_stretch:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={out_w}, height={out_h}{ma})\n"
            )
        elif do_letterbox:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={lb_w}, height={lb_h}{ma})\n"
                f"clip = core.std.AddBorders(clip, left={lb_pad}, right={lb_pad}, top=0, bottom=0, color=[16, 128, 128])\n"
            )
        elif out_w == sq_w and out_h == src_h:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8{ma})\n"
            )
        else:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={out_w}, height={out_h}{ma})\n"
            )
    else:
        if do_stretch:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={out_w}, height={out_h}{ma})\n"
            )
        elif do_letterbox:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={lb_w}, height={lb_h}{ma})\n"
                f"clip = core.std.AddBorders(clip, left={lb_pad}, right={lb_pad}, top=0, bottom=0, color=[16, 128, 128])\n"
            )
        elif out_w == sq_w and out_h == src_h:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8{ma})\n"
            )
        else:
            return (
                f"clip = core.resize.Spline36(clip, width={sq_w}, height={src_h}, format=vs.YUV420P8)\n"
                f"clip = core.resize.Spline36(clip, width={out_w}, height={out_h}{ma})\n"
            )

if do_qtgmc:
    vpy_lines = f"""import vapoursynth as vs
from vsdeinterlace import QTempGaussMC
core = vs.core
clip = core.ffms2.Source(source={SOURCE!r}, fpsnum={native_fpsnum}, fpsden={native_fpsden}, cache=False)
"""
elif has_pulldown:
    vpy_lines = f"""import vapoursynth as vs
core = vs.core
clip = core.ffms2.Source(source={SOURCE!r}, fpsnum={native_fpsnum}, fpsden={native_fpsden}, cache=False)
if not hasattr(core, "tivtc"):
    raise RuntimeError("3:2 inverse telecine was selected, but the VapourSynth TIVTC plugin is not installed. Install TIVTC (TFM/TDecimate) or select non-pulldown input.")
"""
else:
    vpy_lines = f"""import vapoursynth as vs
core = vs.core
clip = core.ffms2.Source(source={SOURCE!r}, fpsnum={native_fpsnum}, fpsden={native_fpsden}, cache=False)
"""

if do_trim:
    vpy_lines += f"clip = core.std.Trim(clip, first={trim_first}, last={trim_last})\n"
vpy_lines += _vhs_crop_lines()

if do_qtgmc:
    vpy_lines += f"""clip = core.resize.Point(clip, format=vs.YUV422P8)
clip = (QTempGaussMC()
    .basic(tr={BASIC_TR})
    .source_match(iterations={SOURCE_MATCH_ITERATIONS}, enhance={SOURCE_MATCH_ENHANCE})
    .lossless(mode=QTempGaussMC.LosslessMode.{LOSSLESS_MODE})
    .sharpen(strength={SHARPEN_STRENGTH})
    .back_blend(mode=QTempGaussMC.BackBlendMode.{BACK_BLEND_MODE}, scale={BACK_BLEND_SCALE})
    .final(tr={FINAL_TR})
    .deinterlace(clip, tff=True))
"""
    if is_pal_25 and (out_fpsnum, out_fpsden) == (25, 1):
        vpy_lines += "clip = core.std.SelectEvery(clip, 2, 0)\n"
elif has_pulldown:
    vpy_lines += f"clip = core.tivtc.TFM(clip, order={ivtc_order})\n"
    vpy_lines += "clip = core.tivtc.TDecimate(clip, mode=1)\n"

vpy_lines += _resize_lines()
vpy_lines += f"clip = core.std.AssumeFPS(clip, fpsnum={out_fpsnum}, fpsden={out_fpsden})\n"
vpy_lines += "clip.set_output()\n"

# -- Write temp vpy for vspipe ----------------------------
vpy_path = os.path.join(tempfile.gettempdir(), "render_inline.vpy")
with open(vpy_path, "w", encoding="utf-8") as f:
    f.write(vpy_lines)

# -- Build ffmpeg args ------------------------------------
# -- Build metadata comment -------------------------------
meta_lines = []
meta_lines.append(f"Rendered with QTGMC Portable by VIVAXD")
meta_lines.append(f"Mode: {mode_label}")
meta_lines.append(f"Source: {'VHS' if is_vhs else 'DVD/digital'}")
meta_lines.append(f"Output: {out_w}x{out_h} @ {out_fps:.3f} fps")
meta_lines.append(f"Audio SR: {audio_sample_rate} Hz")
meta_lines.append(f"CRF: {crf_value}")
if abs(speed_factor - 1.0) > 1e-6:
    meta_lines.append(f"Speed: {speed_factor}")

if do_qtgmc:
    meta_lines.append("QTGMC settings:")
    meta_lines.append(f"  BASIC_TR={BASIC_TR}")
    meta_lines.append(f"  SOURCE_MATCH_ITERATIONS={SOURCE_MATCH_ITERATIONS}")
    meta_lines.append(f"  SOURCE_MATCH_ENHANCE={SOURCE_MATCH_ENHANCE}")
    meta_lines.append(f"  SHARPEN_STRENGTH={SHARPEN_STRENGTH}")
    meta_lines.append(f"  FINAL_TR={FINAL_TR}")
    meta_lines.append(f"  BACK_BLEND_MODE={BACK_BLEND_MODE}")
    meta_lines.append(f"  BACK_BLEND_SCALE={BACK_BLEND_SCALE}")
    meta_lines.append(f"  LOSSLESS_MODE={LOSSLESS_MODE}")

metadata_comment = " | ".join(meta_lines)
ffmpeg_args = [
    os.path.join(PORTABLE_ROOT, "ffmpeg.exe"),
    "-y",
    "-f", "yuv4mpegpipe",
    "-i", "-",
    "-i", SOURCE,
    "-map", "0:v:0",
    "-map", "1:a" if audio_all else f"1:a:{audio_map_index}?",
    "-c:v", "libx264",
    "-crf", str(crf_value),
]

# Video speed filter
vf_filters = []
if speed_factor < 0:
    vf_filters.append("reverse")
    abs_factor = abs(speed_factor)
    if abs(abs_factor - 1.0) > 1e-6:
        vf_filters.append(f"setpts=PTS/{abs_factor}")
elif abs(speed_factor - 1.0) > 1e-6:
    vf_filters.append(f"setpts=PTS/{speed_factor}")

if vf_filters:
    ffmpeg_args += ["-vf", ",".join(vf_filters)]

# Audio filters (trim + tempo / reverse)
af_parts = []
if do_trim:
    af_parts.append(f"atrim=start={trim_start_s:.9f}:end={trim_end_s:.9f},asetpts=PTS-STARTPTS")

if speed_factor < 0:
    af_parts.append("areverse")
    atempo_filter = _build_atempo(abs(speed_factor))
else:
    atempo_filter = _build_atempo(speed_factor)

if atempo_filter:
    af_parts.append(atempo_filter)

if af_parts:
    ffmpeg_args += ["-af", ",".join(af_parts)]

# Colour / aspect metadata
if not do_scale:
    if ":" in aspect_ratio:
        w, h = aspect_ratio.split(":")
        aspect_val = float(w) / float(h)
    else:
        aspect_val = float(aspect_ratio)
    ffmpeg_args += ["-aspect", f"{aspect_val:.6f}"]
else:
    if matrix_out == "709":
        ffmpeg_args += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    elif matrix_out == "470bg":
        ffmpeg_args += ["-colorspace", "bt470bg", "-color_primaries", "bt470bg", "-color_trc", "bt470bg"]
    elif matrix_out == "170m":
        ffmpeg_args += ["-colorspace", "smpte170m", "-color_primaries", "smpte170m", "-color_trc", "smpte170m"]

# Audio codec - force re-encode when speed changes or trim/scale
need_audio_reencode = do_trim or do_scale or abs(speed_factor - 1.0) > 1e-6

if audio_all and OUTPUT.lower().endswith(".mkv") and not need_audio_reencode:
    ffmpeg_args += ["-c:a", "copy"]
elif need_audio_reencode:
    ffmpeg_args += ["-c:a", "aac", "-b:a", "384k", "-ar", str(audio_sample_rate)]
else:
    ffmpeg_args += ["-c:a", "copy"]

if OUTPUT.lower().endswith(".mp4"):
    ffmpeg_args += ["-movflags", "+faststart"]

ffmpeg_args += ["-metadata", f"comment={metadata_comment}"]
ffmpeg_args += ["-progress", "pipe:1", OUTPUT]

# Rendering starts here
_set_console_color(13)
print("-" * 41)
print("           Starting rendering")
print("-" * 41)
_set_console_color(2)

# -- Launch vspipe -> ffmpeg --------------------------------
vspipe_proc = subprocess.Popen(
    [os.path.join(VS_ROOT, "lib", "site-packages", "vapoursynth", "vspipe.exe"), "-c", "y4m", vpy_path, "-"],
    stdout=subprocess.PIPE,
    stderr=None,
)

ffmpeg_proc = subprocess.Popen(
    ffmpeg_args,
    stdin=vspipe_proc.stdout,
    stdout=subprocess.PIPE,
    stderr=None if verbose else subprocess.DEVNULL,
)

# -- Progress bar ------------------------------------------
if CLS and not verbose:
    os.system('cls')
print(f"Mode: {mode_label} | {'PAL' if is_pal else 'NTSC'} ({src_label}) | Output: {out_w}x{out_h} @ {out_fps:.3f} fps | CRF {crf_value}{speed_str}{audio_str}")
print(f"Total output frames: {total}")
print()

bar = tqdm(total=total, unit="f", desc="Rendering", file=sys.stderr)
last_frame = 0
for line in ffmpeg_proc.stdout:
    m = re.search(r"frame=(\d+)", line.decode(errors="replace"))
    if m:
        frame = int(m.group(1))
        if frame != last_frame:
            bar.n = frame
            bar.refresh()
            last_frame = frame
bar.close()

vspipe_proc.wait()
ffmpeg_proc.wait()
os.remove(vpy_path)
print(f"Done -> {OUTPUT}")
input("\nPress any key to continue...")   