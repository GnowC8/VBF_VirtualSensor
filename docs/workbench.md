# Research Workbench — Foundation and Data Acquisition

Verified on Windows, 2026-12-03. This is research tooling for output-part counting;
no detector, tracker, event counting or new measurement algorithm is introduced.

## Start

From `D:/masters_thesis/bowl_feeder_vision_sensor`:

```powershell
.\.venv\Scripts\python.exe -B -m bowlfeeder ui --port 8000 --reload
# Stable acquisition (no source/config watchers):
.\.venv\Scripts\python.exe -B -m bowlfeeder ui --port 8000
```

URL: http://127.0.0.1:8000 . Existing annotation/data preparation remains at
http://127.0.0.1:8000/legacy#extract . Existing files, research data, algorithms
and Git history are preserved. The SDK is at `sdk/mindvision`, as previously approved.

## Architecture and operation

The existing package and dependency boundaries remain. `main.py` injects real
source factories and the existing single `Pipeline` into `AcquisitionService`.
The workbench uses identity/empty pipeline adapters only; acquisition and device
ownership stay outside the HTTP/UI layer. A source lease pauses camera acquisition
when a pipeline stops, retaining the connection. Disconnect releases the SDK handle.
Offline leases retain the decoder across play/step; Close Source releases it.
Application shutdown stops workers, joins them, then releases sources.

The service has one active source and one acquisition worker. Preview retains two
owned frames, never SDK-owned memory. JPEG encoding runs outside the acquisition
worker. Preview is latest-frame oriented and can skip frames; acquired frame counts
are independent. A count is not a device-loss counter. Hardware frame loss is not
measured. Acquisition FPS is host-receipt throughput over the current acquisition;
Source FPS comes from video metadata; Preview FPS is the client preview receipt rate.

Home shares one canvas between Offline and Online. Enter an absolute video path
(no copy), or explicitly approve temporary upload storage. MP4/AVI support depends
on the OpenCV decoder. First/Previous/Next/Timeline use decoder seek and a one-frame
Pipeline run. Play/Pause retain position. Stop returns to frame zero. Fit/Zoom keep
aspect ratio. Metadata includes decoder, duration, frame count, timestamps and format.
Video timing is selected once per source session: verified decoder PTS or explicitly
`video_fps_estimated`. Estimated FPS is declared; no camera exposure timestamp is invented.

Device auto-scans through the official SDK and groups actual devices by interface.
Selecting does not open a camera. Connect initializes the SDK but does not start
acquisition. Online is disabled until connected. Switching to Offline stops camera
acquisition. Stop leaves the camera connected; Disconnect releases it. Configuration
is read from SDK and disabled while acquiring. Exposure, auto exposure, analog-gain
index, frame-speed index, trigger-mode index, resolution presets and pixel format
are mapped to real SDK values. Width/height are read-only actuals, changed via SDK
resolution presets. Unsupported auto gain is disabled. Unknown manufacturer/link
speed metadata is N/A, not inferred. Successful Apply reads values back.

Tools offers video inspection, frame/time sampling, start/end time, PNG/JPEG,
thumbnail preview and JSON manifest plus ZIP. An explicit destination approval is
required before writes. Names have unique run IDs and frame indices; image creation
uses exclusive mode. The source is never overwritten or silently added to a final
research dataset. Extraction is bounded to 300 images and 100000 source frames.
Progress is indeterminate while processing, followed by the actual extracted count.
Cancel/resume and percentage progress are not implemented. Existing annotation tools
remain reachable through the preserved data-preparation link.

Snapshot is a real current frame encoded to lossless PNG in memory through
`/api/workbench/snapshot`; it does not silently write or download to an uncontrolled
location. Live preview continues. Saving to arbitrary directories is not implemented.

## Foundation and development

English, flat light theme, shared design tokens, horizontal configuration-driven
menus, panel dividers and global status bar. Reserved future menus are disabled.
The official HUST PNG is stored locally at `ui/static/hust_logo.png` under the source package; its original aspect ratio and artwork are preserved. Branding can point to an approved local static asset in `configs/workbench.json`.

Development mode keeps a persistent gateway on port8000 serving the shell/static files and dev status. A separately supervised Python API/acquisition worker runs on a private loopback port. API bodies and responses stream through the gateway (uploads are not buffered in full). The supervisor watches Python only and uses controlled shutdown.
CSS/assets update in place; HTML/JS live-reload the page and reconnect to the existing
service. Configuration JSON changes reload shell metadata/menu without restarting
acquisition. The shell stays available while the worker restarts and displays backend status. After a worker restart, the previously connected camera is matched by serial and reconnected to Connected/Idle only; acquisition and recording never auto-start. Reconnect failures remain visible. Backend restart loses in-memory video sources/frames;
file-picker selections cannot survive a page reload. Shell restores selected workspace;
not every unsaved property edit, zoom or form field is restored yet. Stable mode has
no watcher and never mutates an active run configuration.

## Evidence and acceptance

| Task | Status | Evidence | Limitation |
|---|---|---|---|
| Foundation | PASS | Browser screenshot: light shell, Home/Device/Tools navigation, actual statuses | Official logo placeholder |
| Hot Reload | PASS | Live menu changes observed; existing CSS/config/restart hardware probes | Vanilla Live Reload, not module HMR; some draft UI state lost |
| Offline Video | PASS | Fixture AVI open, metadata, frame 0 to 1 in browser; seek/play tests | Research-video/variable-frame-rate codec coverage pending |
| Device Discovery | PASS | SDK reports MV-GE200GC, friendly name Z J-S300C-T, GigE/IP/serial/firmware | Missing SDK metadata shown N/A |
| Camera Connection | PASS | Browser Connect remains IDLE; actual disconnect/reconnect test | Physical unplug/replug pending |
| Camera Configuration | PARTIAL | SDK values/ranges; unchanged frame-speed Apply/readback succeeded | Changed resolution/pixel-format/trigger presets not hardware-validated; auto-gain unsupported |
| Online Acquisition | PASS | Browser displayed real 1600x1200 frames; Stop remained CONNECTED | Physical cable-loss test pending; no device-drop claim |
| Extract Frames | PASS | Frame and second sampling, PNG download and JSON manifest tests | Bounded synchronous extraction; no cancel/percentage progress |

Browser screenshots of Foundation, Device settings, Online, Offline fixture and Tools
were displayed inline during verification. No claim that screenshot PNG files were
exported to the approved report directory. Fixtures/test outputs are exclusively at
`D:/masters_thesis/reports/research_workbench_phase01_02/pytest_tmp/`.

New files: application/acquisition_service.py, ui/workbench.py, ui/static/workbench.html,
ui/static/workbench.js, ui/static/workbench.css (all under src/bowlfeeder),
configs/workbench.json, tests/test_workbench.py and this document. Existing edited
integration files: main.py, acquisition/mindvision.py, acquisition/video_source.py,
core/models.py (separately approved timestamp enum), ui/server.py, ui/offline.py,
ui/presenter.py, tools/check_boundaries.py, README and architecture documentation.
No model, raw video or research dataset was moved/deleted; no commit/push occurred.


## UI feedback update — 2026-12-03

Home Online now hides local video path/open/upload/close controls. The development
badge is hidden while live-reload remains active. Header uses a compact flat white
layout with burgundy title/accent; the official local logo file is pending explicit
approval of `src/bowlfeeder/ui/static/hust_logo.png`. Official source identified:
https://hust.edu.vn/uploads/sys/logo-dhbk-1-02_130_191.png .

Camera Configuration is available directly on Home Online. The SDK supports rotation
(CCW 0/90/180/270), mirror horizontal/vertical, monochrome, gamma, contrast and
saturation. These affect SDK output, not just canvas display, and are attached as
frame provenance. Stop Live before Apply; current values and supported ranges are
queried from SDK. A real 90-degree+monochrome test returned 1200x1600 frames and a PNG
with matching dimensions. Original settings were restored after testing.

Snapshot now freezes the actual frame at button-click, displays a PNG preview and
asks for an absolute .png path every time. Saving requires explicit approval of that
path and creating its parent directory if needed. An optional per-tab session folder
is remembered; filenames remain unique. The proposed initial suggestion is
`D:/masters_thesis/bowl_feeder_vision_sensor/data/working/images/` with
`snapshot_<date_time>_<id>.png`. Showing this suggestion creates no folder or image.
Cancel writes nothing. Saving uses exclusive creation and refuses overwrites. Four
captured images are retained at most; old tickets expire. The saved bytes always
match the captured frame even while Live continues. No continuous video recording
is added. Tests save fixtures only under the approved report pytest_tmp tree.

48 targeted tests passed after this update; browser verified Online-only toolbar,
new SDK settings, path approval modal and Cancel. No real camera snapshot was written
to a user data folder during this verification. Logo path approval is still pending.

- Subsequent explicit user approval received for local logo file and default snapshot folder. Downloaded the official HUST PNG unchanged to src/bowlfeeder/ui/static/hust_logo.png and updated configs/workbench.json; logo is local and no runtime Internet dependency. No placeholder remains in current header. Snapshot data directory is suggested only; actual files/folders are created after the per-save UI approval.

The gateway itself is a long-lived development process. Changes to its Python implementation require restarting the development command to take effect; ordinary worker source edits reload automatically. Closing that process or rebooting Windows still stops the local site. Reconnection intent lives in memory for this development session, not on disk.

Open Video now invokes the native Windows file chooser and opens the original path directly without copying or moving it. Dropped files still use the explicitly approved local-upload workflow; Cancel upload aborts the active XHR and incomplete upload cleanup runs on disconnect. Completed copies are retained. Camera Configuration is the only Online inspector heading.

Capture names: vid_DDMMYYYY_HHMMSS.avi is generated by the backend at Record approval/start, img_DDMMYYYY_HHMMSS.png at Snapshot capture. Both use Vietnam UTC+7; no random suffix. Existing files are never overwritten; a same-second collision requires a later capture or an explicit alternative snapshot name. Companion video files share the basename. Recording FPS is automatically measured at start (no manual FPS field); the CFR AVI header is nominal and per-frame timing remains in timestamps.jsonl. MP4 encoding is not implemented.

Auto record: Start Live, open Record Video, enable Auto record, set Start after (default5seconds) and Record for (default60seconds), approve Schedule recording. One clip only. Backend monotonic timer controls waiting/start/stop, independent of browser tab/reload; no file is opened during countdown. Filename and FPS are resolved at actual delayed start. Cancel countdown creates no video; early Stop Recording finalizes a shorter clip. Stop Live/disconnect/backend restart cancels the job, never resumes it automatically. Live view continues after timed recording ends. Limits: delay0–3600seconds, duration above0 up to3600seconds. Capture is limited to the time window, with frame-rate granularity, OS scheduling and possible dropped frames; CFR AVI playback duration is not a promise of exactly60.000seconds. Manifest includes requested delay/duration and first/last saved acquisition timestamps, with frame counts/drops. No repeated batch scheduling yet.

Recording review (supersedes earlier direct-save descriptions): both manual and timed recording write only to the approved data/working/recording_drafts/<session_id>/ directory. After finalization, Preview opens automatically with Play/Pause and frame seeking. Preview uses an independent video source through the same Pipeline class and never changes/stops the live camera source. Review later closes playback while retaining the draft; Review clip reopens it. One pending draft must be resolved before recording another clip.
Save video explicitly approves the displayed final AVI path and matching timestamps/manifest files. Exclusive writes prevent overwriting any existing destination; copy failure rolls back only newly created final files and retains the draft. After successful Save, only that draft's three files are removed. Discard removes exactly those draft files, not old recordings. Complete draft manifests are read at startup to recover a pending review after controlled restart; corrupt/incomplete crash remnants are preserved for manual inspection, never auto-saved/deleted. Zero-frame/broken drafts may fail playback but still expose Discard. The approved temporary root remains available for later recordings.
working/videos replaces working/sources. Existing eight files were renamed as a directory, preserving file contents; default upload/record destinations and per-tab old record-directory preference now map to videos. archives currently contains an extraction ZIP, manifests its matching provenance JSON: retained because extraction/gallery exports use them. Historical source paths embedded in old manifests are preserved as provenance.

Viewer scale is relative to Fit:100% fits the current viewport,125% is1.25times that display size (not1:1sourcepixels). Type10–800% or use+/−. Right-click the percentage to Save current scale as default or Reset default to Fit. The default is stored only in this browser's localStorage for the127.0.0.1:8000origin; it survives page/browser reopening but is not shared with other browsers. Source image pixels and recording dimensions are unchanged. Resize recalculates Fit while retaining the relative percentage.

Tools -> Extract Frames now uses a dropdown and a dedicated #extract workspace. Select a recorded working/videos clip from the project list, use the offline video already opened on Home, or request the Windows chooser. Source inspection/seek uses a separate video-only AcquisitionService through the existing Pipeline and does not switch the main camera source. Preview metadata includes resolution/FPS/duration/frame count/size/decoder/timestamp basis. No input video copy is created.
Choose sampling by seconds or frame interval, start/end seconds, up to300images and PNG(lossless)/JPEG. The output dataset folder is approved before creating images/, manifests/ and archives/. Exported frames keep original dimensions/orientation; manifest records sequence/source time/timestamp basis/pixel format/transforms plus sourcefile byte count. Gallery opens original images; ZIP includes images and manifest. These are unlabelled training inputs, not annotations/models/ROI definitions. Split training/validation/test by recording session during later dataset preparation to avoid adjacent-frame leakage.
Current limitations: extraction request is bounded but synchronous, with an indeterminate working indicator (no percentage/cancel); only the inspector source survives a frontend reload while its backend is running, not unsaved form settings/gallery state. Native Windows chooser was requested during QA but its window was not available on the controlled desktop; project-video selection is verified and usable. A failed extraction rolls back only files newly created by that attempt; existing images and exports are preserved. Use a moderate sample interval for large videos.


Extract source controls: Choose video requests an external file; Video from Home reuses the offline video already open on Home (disabled for Online); Recordings in working/videos selects an existing project recording without copying it. Selected video (read-only) displays the full source path. The old annotation-workspace shortcut was removed from Extract only; legacy annotation functionality remains separate.

Extracted image naming: vid_03122026_155847.avi produces img_03122026_155847_f000001.png for the first original frame, or f000031 for original frame 31. The number is the position in the source video, starting at 1, not extraction order. JPEG uses .jpg. Manifest sequence stays zero-based and frame_number is one-based. Other video basenames are retained after an img_ prefix with unsafe characters normalized. A collision requires another dataset folder; no existing image is overwritten. The UI previews the naming convention. Historical extracted files are not renamed.

Extract source selection simplified by user request: only Choose video remains; Video from Home and the project recordings dropdown were removed. The selected source path remains read-only. Historical descriptions above record previous versions. No source videos were moved/deleted.

Filename update: extracted frame numbers no longer have zero padding: img_03122026_155847_f1.png, f31.png, etc. Numbers still identify the original source frame starting at 1; historical files are unchanged.


Shared draft storage (supersedes recording_drafts): data/working/temp_draft/videos/<session>/ holds recording AVI and sidecars; temp_draft/images/<session>/ holds extraction image files plus JSON. The former recording_drafts directory was empty during migration and removed; new recording defaults use temp_draft/videos. Historical final media are untouched.
Extract review: Extract Frames creates only temporary images, not final dataset files. Click thumbnail for large preview; Keep image checkboxes exclude unwanted images. Save selected images asks approval of the exact final dataset, writes selected images plus reviewed manifest exclusively, and removes that draft. Discard removes only its draft. Optional Create ZIP is unchecked by default; archives remains for explicitly requested ZIP exports. Save failure rolls back only newly created destination files and retains the draft. Complete image drafts can be recovered after backend restart/page reload; incomplete/corrupt remnants are preserved. Checkbox choices reset to all kept after page reload, so review selection again before Save. Existing legacy direct extraction API remains compatible; the new workbench explicitly requests draft mode.
Verification:61 targeted tests passed,1 wheel test deselected; JS syntax, touched Python lint/format and boundaries checked. Browser recovered a 3-image QA fixture draft, opened full-size preview and changed Keep3/3 to2/3 with ZIP off; discarded that QA draft via API after verification, without saving final images. No main camera commands issued; live camera stayed Connected during browser review.
