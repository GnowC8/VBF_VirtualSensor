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

Tools -> Annotate (#annotate): choose New project, enter a display name and a lowercase folder ID, approve creation, then Upload images. Shared project root: D:/masters_thesis/bowl_feeder_vision_sensor/data/projects/<project_id>/. project.json holds stable class IDs and image IDs, original filenames, dimensions and SHA-256; images/ holds original upload bytes; annotations/<image_id>.json holds boxes in original-image pixel coordinates, revision and draft/reviewed/negative state. Visiting/listing projects creates no folders. Uploads preserve filenames and reject duplicate bytes, case-insensitive name collisions, invalid paths and undecodable images; limit32MiB/image and40megapixels. PNG/JPEG/BMP/WebP accepted. No thumbnails/cache/ZIP files generated.
Annotate supports multiple image uploads, per-image navigation, class addition, drawing/selecting/moving boxes, resizing with the bottom-right handle, deleting a box, Undo/Redo, Fit and zoom. Save labels explicitly confirms the destination; use Reviewed objects present for nonempty reviewed labels, Reviewed no objects for explicit negative examples, or Draft. Leaving a dirty image/editor warns before abandoning unsaved changes. Reopen the project after restart to continue. Revision checks reject stale saves from another tab. This is a single-process local editor, not a multi-user annotation service.
Current scope: manual bounding boxes only. AI suggestions, polygon masks, dataset versions/train-val-test export and direct Extract-to-project registration are subsequent work. Existing Extract save behavior and data/working are preserved; upload selected extracted images into the project for now. Upload does not infer original-video/session provenance from a filename, so session grouping must be added before dataset splitting. Storage writes use the approved JSON/image paths without temporary backups; abrupt process/disk failure during a write is not transactionally recoverable in this first version. No automatic deletes or migration of historical images.
Validation:59 targeted regression tests passed (one wheel test deselected); lint/format, dependency boundary and JS syntax checks pass. Browser QA on isolated8012 with approved fixture root verified drawing, Undo/Redo, moving/resizing, Save and reload persistence. Main8000 displays Annotate with no production project created. Browser file-chooser upload interaction has not been exercised; image upload API was tested.

Open project update: Annotate uses an Open project button instead of a dropdown. It invokes the browser-native file chooser; select project.json from an existing project under data/projects. The selected JSON supplies the project ID, and the server opens the registered project without copying images. New project remains the creation action. Refresh reopens the current project with the unsaved-change guard. The previous backend tkinter folder chooser was not visible on the controlled desktop, so this action no longer uses it.

View -> Show guides enables/disables hover explanations for existing controls and future data-guide entries. Default on; browser-local preference workbench-show-guides survives reload. Existing guide texts are preserved; locations/text for additional guides remain to be selected by the user. No overlay display types are invented. Annotate Refresh button removed as redundant: uploads and saves update the view, reopening a project reloads it. annRefresh remains an internal read-only metadata refresh function.

Shared image registration: opening an annotation project reconciles unregistered images from its images/ directory into project.json without copying, renaming or changing labels/stable IDs. Extraction manifests attach source-video and original frame/time provenance. Extraction review is not annotation review; new images remain unlabelled. Extract draft Save now uses the currently displayed Output folder (not a stale draft destination), writes images/ and manifests/ as siblings, and registers the resulting images for managed projects before completing Save. Selecting a managed project's images subfolder is rejected to prevent images/images. Add images replaces Upload images; identical content is reused with concise counts, same-name different bytes still conflicts. Generic non-project extraction outputs continue to work; no arbitrary output folder is silently turned into a project. JSON writes retain the earlier non-crash-atomic storage limitation.

SAM-assisted annotation: optional annotation extra declares the installed Ultralytics integration. Main composition injects SAMBoxProposer from vision/annotation_assist.py; UI imports no concrete model. Approved checkpoint models/annotation/sam2.1_t.pt is loaded lazily (never auto-downloaded). Runtime settings/cache redirected to models/annotation/runtime, offline/no auto-install, prediction save/save_txt/save_crop/show/visualize disabled. Runtime is ignored by Git; binary weight ignore already applies. Annotate AI propose boxes generates class-agnostic candidates for the current image; SAM click lets the user click inside an object. Small point batches bound GPU memory. Requests are serialized; concurrent inference returns a visible busy error. Original-image coordinates and mask-quality scores returned; quality is not class confidence. Broad background/guide/trap candidates can occur, and no guarantee of rubber-part detection is made.
Purple candidates remain browser-memory-only, separate from accepted annotations. Select a candidate, choose/add a class, Accept with selected class, optionally edit/delete/Undo, then Save labels with desired review status. Discard proposals removes only unsaved suggestions. Existing labels are never automatically replaced, and missing-class state does not prevent generating SAM proposals. Leaving unsaved labels or proposals warns. Current scope is current-image automatic proposals and point assistance, not multi-image batch labeling/training or polygon export. No model is trained by saving labels.
New project UX: Project name is the display name; Folder name is automatically suggested from it (e.g. Rubber parts -> rubber_parts) and remains editable until creation. Explanations shown in the dialog. Without a class, Draw box is disabled and the page explains Add class first. Select/move requires an existing box. SAM proposals can be generated without a class and accepted only after assigning one.
Validation:62 targeted tests passed (one wheel test excluded); lint/format, boundaries and JS syntax pass. Real SAM2.1Tiny whole-image test on1600x1200 returned5 mostly broad-region candidates in19.21s including cold loading; API point[1000,600] on f1171 returned one296x316box in3.47s, later warmed browser point response0.4s. These are individual observations, not benchmark/accuracy results. Production image/label/project file hashes unchanged by suggestion request. Browser verified purple proposal and disabled Accept until class assigned. No production class/label created by agent.

Open project folder update: browser-native directory input now selects the project folder, automatically discovers its top-level project.json, reads only that metadata locally and opens the configured project by ID. Images are not uploaded/copied by this action. Selecting images/ or the parent projects/ folder shows a clear error. The directory picker may use browser wording about selecting/uploading folder contents; the application only reads the project manifest. SAM replacement confirmation is not an error: OK replaces pending AI proposals only; Cancel keeps them. Accepted annotation boxes are retained.


Save status simplified: only Draft and Reviewed. Reviewed accepts an image with validated object boxes or a manually reviewed empty image. Historical negative records are presented as Reviewed without rewriting the saved file on read; new saves persist draft/reviewed. Object class OK/NG remains independent of image review status. Selecting a status still requires explicit Save labels.

SAM progress: AI propose boxes and SAM click show an indeterminate progress bar and elapsed seconds while waiting for local inference. No completion percentage is fabricated. The first model load may take longer. Success/error clears the timer and hides progress; inference result or error remains in the status message. No automatic label save.

Class colors: Add class includes8 familiar swatches (green/red/blue/orange/yellow/purple/cyan/pink), not a free color wheel. Selected color persists on class metadata in project.json; boxes, filled name tags and annotation-list accents use it. Selected boxes retain class color with thicker outline/resize handle. Tag foreground switches black/white for readability. Historical classes without color use stable ID-based palette fallback without bulk rewriting metadata or labels.


Annotate image navigation simplified: Previous/Next removed; select images using the left thumbnail list. Select / move remains the box editing mode: select/move existing accepted/manual box, resize from bottom-right handle. It does not change image selection or pan the image.



Iterative annotation learning: Reviewed labels are snapshotted into project/training/run_<id>/ (images, normalized YOLO TXT, YAML, JSON manifests/progress, PT weights, CSV, TXT logs). Train YOLO11n starts a separate process using the existing bowlfeeder.vision.annotation_assist module. One heavy GPU job at a time; SAM unloads before training. No Reviewed/object examples blocks Train; scarce data/classes warn but permit trials. Seed fitting disables validation and reports no held-out accuracy. Auto Label requires a completed model, processes non-Reviewed images and stores separate class/confidence proposals; Load detector proposals and Accept (or Accept all predicted labels), inspect then explicitly Save. Original saved labels remain unchanged until Save. Cancel terminates the worker. Every Train starts from the approved pretrained YOLO11n using the latest Reviewed snapshot; it does not silently retrain after Save. This model is an annotation aid, not an automatically adopted counting model.

Right-click the selected Object class to open the same eight-color palette. Save color updates only class metadata; IDs, names, boxes and review status remain unchanged. Cancel leaves the prior color.

Per-image annotation workflow: SAM click is removed from the UI. In Annotations, Auto Label this image uses the trained model/confidence selected above and filters the existing asynchronous Auto Label endpoint by image_id. Reviewed images remain protected. Existing working boxes require replacement confirmation; successful predictions replace only the editable in-memory boxes with Undo support, set Draft, and require explicit Save. No detections yields zero working boxes with an explicit message. Failures retain previous working/saved labels; progress and cancellation reuse the learning job. Manual Draw/Select/class controls are custom Canvas UI, independent of SAM.

Update model: select a completed model, choose epochs and click Update model. This starts a NEW fine-tuning run from that model last.pt (fresh optimizer, not interrupted-run resume), using all current saved Reviewed images. The prior checkpoint remains unchanged; manifest records parent_model, initial checkpoint path and SHA256. Class ID/name/order must match the parent (color-only edits are allowed); otherwise use fresh Train YOLO11n. Select the new completed model for subsequent Auto Label. No automatic update on Save or guarantee of improved accuracy. Existing Train remains pretrained initialization.

Physical model directory naming now matches dropdown name: training/yolo11n_DDMMYY_HHMMSS_Nimg/ in UTC+7. N is the immutable Reviewed snapshot count. Existing six rubber_part runs migrated with JSON/YAML references updated and binary/image/log hashes preserved. manifest created_at_ns determines sorting. Parent-model references use new directory IDs. Existing checkpoint embedded historical training args/log text remains unchanged; training explicitly supplies current data/output paths. Same-second duplicate names are rejected with retry instruction.

Home Run Inference (offline phase1): select project/completed model and confidence under Source Explorer. Run seeks current displayed source frame and processes the video through the same Pipeline; overlays carry matching observer detections. Play/Pause resumes/pauses the configured inference; Stop inference pauses source and clears inference configuration, enabling raw Play. Source changes clear configuration/overlays. Inference does not save video/labels or retrain weights. Pipeline processing FPS excludes observer rendering/transmission and offline pacing; display may skip previews, processing does not skip frames. Existing GPU lock excludes SAM/learning jobs. Online inference remains disabled in this phase. View Expand sections checkbox controls persisted default accordion expansion.

Online inference enabled: connect camera, select Online/project/model/confidence, Run inference starts one SDK acquisition owner through the same Pipeline. Stop inference pauses acquisition and retains camera connection; Start/Stop Live can resume/pause the configured inference. No recording/export or annotation saving. Live progress reports processed-frame count rather than finite-video percentage. Received FPS (wall) includes inference/source wait and is not an independent sensor exposure-rate measure; SDK dropped frames and end-to-end latency are not yet instrumented.
